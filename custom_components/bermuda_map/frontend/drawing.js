// Ctrl angle constraint in world coordinates. Clip along the ray, not each axis,
// so floor boundaries cannot turn a 45-degree segment into an arbitrary angle.
export function wallEndpoint(point, anchor, constrained, floor) {
  if (!anchor || !constrained) return point;
  const dx = point[0]-anchor[0], dy = point[1]-anchor[1];
  const octant = (Math.round(Math.atan2(dy,dx)/(Math.PI/4))+8)%8;
  const [ux,uy] = [[1,0],[1,1],[0,1],[-1,1],[-1,0],[-1,-1],[0,-1],[1,-1]][octant];
  let length = Math.max(0,(dx*ux+dy*uy)/(ux*ux+uy*uy));
  for (const [origin,direction,bound] of [[anchor[0],ux,floor.width],[anchor[1],uy,floor.height]]) {
    if (direction) length = Math.min(length, (direction>0?bound-origin:origin)/Math.abs(direction));
  }
  return [anchor[0]+ux*length,anchor[1]+uy*length];
}
