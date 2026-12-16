/**
 * Scout Analysis API — thin serverless wrapper for /api/analyze.
 *
 * This is an LLM (Claude Vision) endpoint, NOT computer vision.
 * It accepts { frameUrls: string[] } or { imageData, mimeType } and
 * delegates to the existing analyzeAthlete function from /api/analyze.
 *
 * IMPORTANT: Results are LLM interpretation, not YOLO/CV measurements.
 */

import { analyzeAthlete } from '../analyze';

const ALLOWED_ORIGINS = [
  'https://ada2ai.vercel.app',
  'http://localhost:3002',
  'http://localhost:3000',
];

function setCORsHeaders(req: any, res: any) {
  const origin = req.headers?.origin || req.headers?.Origin;
  if (origin && ALLOWED_ORIGINS.includes(origin)) {
    res.setHeader('Access-Control-Allow-Origin', origin);
  }
  res.setHeader('Access-Control-Allow-Methods', 'POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');
  res.setHeader('Vary', 'Origin');
}

export default async function handler(req: any, res: any) {
  setCORsHeaders(req, res);

  if (req.method === 'OPTIONS') return res.status(200).end();
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' });

  try {
    const { imageData, mimeType, frameUrls } = req.body;

    // If frameUrls provided, analyze the first frame
    let base64Data = imageData;
    let detectedMime = mimeType || 'image/jpeg';

    if (!base64Data && frameUrls?.length > 0) {
      // Fetch first frame URL and convert to base64
      const frameRes = await fetch(frameUrls[0]);
      if (!frameRes.ok) {
        return res.status(400).json({ error: 'Failed to fetch frame URL' });
      }
      const buf = await frameRes.arrayBuffer();
      base64Data = Buffer.from(buf).toString('base64');
      detectedMime = frameRes.headers.get('content-type') || 'image/jpeg';
    }

    if (!base64Data) {
      return res.status(400).json({ error: 'imageData or frameUrls required' });
    }

    const report = await analyzeAthlete(base64Data, detectedMime);

    // Label result as LLM, not CV
    return res.status(200).json({
      ...report,
      _analysis_type: 'LLM (Claude Vision)',
      _is_cv: false,
    });
  } catch (error: any) {
    console.error('Scout analyze error:', error);
    return res.status(500).json({
      error: 'Analysis failed',
      details: error?.message || 'Unknown error',
    });
  }
}
