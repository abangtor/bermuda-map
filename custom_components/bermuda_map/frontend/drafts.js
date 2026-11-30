// Memory-only navigation recovery. Never persist private floor plans to browser storage.
const cache = new WeakMap();
export function keepDraft(connection, userId, entryId, map, floorId) {
  if (!connection || !userId || !entryId) return;
  cache.set(connection, {userId, entryId, map: structuredClone(map), floorId});
}
export function recoverDraft(connection, userId, entryId) {
  const saved = connection && cache.get(connection);
  return saved?.userId === userId && saved.entryId === entryId ? structuredClone(saved) : null;
}
export function forgetDraft(connection) { if (connection) cache.delete(connection); }
