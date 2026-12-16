/**
 * AI Provider — Unified interface for vision + text analysis
 * Strategy: Anthropic Claude (primary) → OpenAI GPT-5.5 (fallback)
 * 
 * Supports:
 *   - Vision analysis (image + prompt → JSON)
 *   - Text analysis (prompt → JSON)
 * 
 * Environment:
 *   ANTHROPIC_API_KEY — if set, uses Claude (sonnet for vision, opus for scout)
 *   OPENAI_API_KEY — required for GPT-5.5 fallback
 *   OPENAI_MODEL   — defaults to gpt-5.5
 */
import Anthropic from "@anthropic-ai/sdk";

// ─── Types ────────────────────────────────────────────────────────────
export interface VisionRequest {
  /** Base64-encoded image data */
  imageBase64: string;
  /** MIME type of the image */
  mediaType?: "image/jpeg" | "image/png" | "image/gif" | "image/webp";
  /** System prompt */
  systemPrompt: string;
  /** User message (text accompanying the image) */
  userMessage: string;
  /** Max tokens for response */
  maxTokens?: number;
}

export interface TextRequest {
  /** System prompt */
  systemPrompt: string;
  /** User message */
  userMessage: string;
  /** Max tokens for response */
  maxTokens?: number;
}

export interface AIProviderResponse {
  /** Raw text response */
  text: string;
  /** Which provider was used */
  provider: "anthropic" | "openai";
  /** Which model was used */
  model: string;
}

// ─── Provider Detection ────────────────────────────────────────────────

function hasAnthropicKey(): boolean {
  return !!process.env.ANTHROPIC_API_KEY;
}

function hasOpenAIKey(): boolean {
  return !!process.env.OPENAI_API_KEY;
}

function getOpenAIModel(): string {
  return process.env.OPENAI_MODEL || "gpt-5.5";
}

function getOpenAIBaseUrl(): string {
  return (process.env.OPENAI_BASE_URL || "https://api.openai.com/v1").replace(/\/$/, "");
}

// ─── Anthropic Provider ────────────────────────────────────────────────

let anthropicClient: Anthropic | null = null;

function getAnthropicClient(): Anthropic {
  if (!anthropicClient) {
    anthropicClient = new Anthropic({ apiKey: process.env.ANTHROPIC_API_KEY });
  }
  return anthropicClient;
}

async function anthropicVision(req: VisionRequest, model: string): Promise<AIProviderResponse> {
  const client = getAnthropicClient();
  const mediaType = req.mediaType || "image/png";

  const response = await client.messages.create({
    model,
    max_tokens: req.maxTokens || 4096,
    system: req.systemPrompt,
    messages: [
      {
        role: "user",
        content: [
          { type: "image", source: { type: "base64", media_type: mediaType, data: req.imageBase64 } },
          { type: "text", text: req.userMessage },
        ],
      },
    ],
  });

  const textBlock = response.content.find((b) => b.type === "text");
  return {
    text: textBlock && textBlock.type === "text" ? textBlock.text : "",
    provider: "anthropic",
    model,
  };
}

async function anthropicText(req: TextRequest, model: string): Promise<AIProviderResponse> {
  const client = getAnthropicClient();
  const response = await client.messages.create({
    model,
    max_tokens: req.maxTokens || 4096,
    system: req.systemPrompt,
    messages: [{ role: "user", content: req.userMessage }],
  });

  const textBlock = response.content.find((b) => b.type === "text");
  return {
    text: textBlock && textBlock.type === "text" ? textBlock.text : "",
    provider: "anthropic",
    model,
  };
}

// ─── OpenAI Provider ───────────────────────────────────────────────────

function extractOpenAIText(data: any): string {
  if (typeof data.output_text === "string") return data.output_text;
  const chunks: string[] = [];
  for (const item of data.output || []) {
    for (const content of item.content || []) {
      if (typeof content.text === "string") chunks.push(content.text);
    }
  }
  return chunks.join("\n");
}

async function callOpenAI(body: Record<string, unknown>): Promise<AIProviderResponse> {
  const model = getOpenAIModel();

  if (!hasOpenAIKey()) {
    throw new Error("OPENAI_API_KEY is required for GPT-5.5 analysis fallback.");
  }

  const response = await fetch(`${getOpenAIBaseUrl()}/responses`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${process.env.OPENAI_API_KEY}`,
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    const errText = await response.text();
    throw new Error(`OpenAI GPT-5.5 error (${response.status}): ${errText}`);
  }

  const data = await response.json();
  return {
    text: extractOpenAIText(data),
    provider: "openai",
    model: data.model || model,
  };
}

async function openaiVision(req: VisionRequest): Promise<AIProviderResponse> {
  const model = getOpenAIModel();
  const mediaType = req.mediaType || "image/png";

  return callOpenAI({
    model,
    instructions: req.systemPrompt,
    input: [
      {
        role: "user",
        content: [
          { type: "input_text", text: req.userMessage },
          { type: "input_image", image_url: `data:${mediaType};base64,${req.imageBase64}` },
        ],
      },
    ],
    max_output_tokens: req.maxTokens || 4096,
  });
}

async function openaiText(req: TextRequest): Promise<AIProviderResponse> {
  const model = getOpenAIModel();

  return callOpenAI({
    model,
    instructions: req.systemPrompt,
    input: [
      {
        role: "user",
        content: [{ type: "input_text", text: req.userMessage }],
      },
    ],
    max_output_tokens: req.maxTokens || 4096,
  });
}

// ─── Unified API ───────────────────────────────────────────────────────

/**
 * Analyze an image with a vision-capable model.
 * Uses Anthropic Claude if API key is set, otherwise falls back to OpenAI GPT-5.5.
 */
export async function analyzeVision(req: VisionRequest): Promise<AIProviderResponse> {
  if (hasAnthropicKey()) {
    try {
      return await anthropicVision(req, "claude-sonnet-4-20250514");
    } catch (err) {
      console.warn("[AI Provider] Anthropic vision failed, falling back to OpenAI GPT-5.5:", (err as Error).message);
    }
  }
  return openaiVision(req);
}

/**
 * Analyze text with a text-capable model.
 * Uses Anthropic Claude if API key is set, otherwise falls back to OpenAI GPT-5.5.
 */
export async function analyzeText(req: TextRequest): Promise<AIProviderResponse> {
  if (hasAnthropicKey()) {
    try {
      return await anthropicText(req, "claude-sonnet-4-20250514");
    } catch (err) {
      console.warn("[AI Provider] Anthropic text failed, falling back to OpenAI GPT-5.5:", (err as Error).message);
    }
  }
  return openaiText(req);
}

/**
 * High-quality vision analysis (for scout reports — uses opus if available).
 */
export async function analyzeVisionPremium(req: VisionRequest): Promise<AIProviderResponse> {
  if (hasAnthropicKey()) {
    try {
      return await anthropicVision(req, "claude-opus-4-5-20250514");
    } catch (err) {
      console.warn("[AI Provider] Anthropic opus vision failed, falling back to OpenAI GPT-5.5:", (err as Error).message);
    }
  }
  return openaiVision({ ...req, maxTokens: req.maxTokens || 4096 });
}

/**
 * Health check — returns provider status
 */
export function getProviderStatus(): { vision: string; text: string; provider: string } {
  return {
    vision: hasAnthropicKey() ? "claude-sonnet-4" : getOpenAIModel(),
    text: hasAnthropicKey() ? "claude-sonnet-4" : getOpenAIModel(),
    provider: hasAnthropicKey() ? "anthropic" : "openai",
  };
}
