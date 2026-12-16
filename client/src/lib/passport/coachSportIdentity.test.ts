import { describe, it, expect, vi, beforeEach } from 'vitest';
const state = vi.hoisted(() => ({ from: vi.fn(), links: [{ coach_id: 'football-coach', player_id: 'player', status: 'active' }], players: [{ id: 'player', user_id: 'profile', profile: { id: 'profile', full_name: 'Athlete' } }], error: null as Error | null }));
vi.mock('@/lib/supabase', () => ({ supabase: { schema: (schema: string) => { expect(schema).toBe('public'); return { from: state.from }; } } }));
import { getAssignedSportPlayers } from '@/services/sportIdentity';
beforeEach(() => {
  state.links = [{ coach_id: 'football-coach', player_id: 'player', status: 'active' }];
  state.players = [{ id: 'player', user_id: 'profile', profile: { id: 'profile', full_name: 'Athlete' } }];state.error = null;state.from.mockReset();
  state.from.mockImplementation(table => {
    const query = { select: vi.fn(), eq: vi.fn(), maybeSingle: vi.fn(), in: vi.fn(), then: undefined as unknown };
    query.select.mockReturnValue(query);query.eq.mockImplementation((key,value) => { if(table==='football_coach_players')expect([key,value]).toEqual(['status','active']);return query });
    query.in.mockImplementation((key,ids) => { expect(table).toBe('players');expect(key).toBe('id');expect(ids).toEqual(['player']);return Promise.resolve({data:state.players,error:null}) });
    if(table==='football_coach_players')query.then=(resolve: (value: unknown)=>unknown)=>Promise.resolve({data:state.links,error:state.error}).then(resolve);
    return query;
  });
});
describe('existing football coach assignment authorization', () => {
 it('resolves only explicitly RLS-authorized football assignments',async()=>{expect(await getAssignedSportPlayers('coach')).toEqual(state.players);expect(state.from.mock.calls.map(c=>c[0])).toEqual(['football_coach_players','players'])});
 it('does not use a profile-role lookup as a substitute for Football assignment RLS',async()=>{await getAssignedSportPlayers('coach');expect(state.from.mock.calls.map(c=>c[0])).not.toContain('profiles')});
 it('does not query an empty actor id',async()=>{expect(await getAssignedSportPlayers('')).toEqual([]);expect(state.from).not.toHaveBeenCalled()});
 it('never falls back to public players when assignments are absent',async()=>{state.links=[];expect(await getAssignedSportPlayers('coach')).toEqual([]);expect(state.from).toHaveBeenCalledTimes(1)});
 it('fails closed on assignment access failure',async()=>{state.error=new Error('denied');await expect(getAssignedSportPlayers('coach')).rejects.toThrow('denied');expect(state.from).toHaveBeenCalledTimes(1)});
 it('rejects a player outside the assigned ids',async()=>{state.players[0].id='other';await expect(getAssignedSportPlayers('coach')).rejects.toThrow('player/profile mismatch')});
 it('rejects a mismatched joined profile',async()=>{state.players[0].profile.id='other';await expect(getAssignedSportPlayers('coach')).rejects.toThrow('player/profile mismatch')});
});
