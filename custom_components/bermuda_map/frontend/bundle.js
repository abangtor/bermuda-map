// Portable JSON bundles: validation uses WS, private images use authenticated HTTP.
import {clone, command, readAsset, upload} from "./api.js";
const MAX_IMAGE_BYTES = 20 * 1024 * 1024;
export const MAX_BUNDLE_BYTES = 30 * 1024 * 1024;
const mimeTypes = new Set(["image/png", "image/jpeg", "image/webp"]);
const referenced = map => [...new Set(map.floors.flatMap(f=>f.background?[f.background.asset_id]:[]))];
function encode(blob) {
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",",2)[1]);
    reader.onerror=()=>reject(new Error("Image read failed"));reader.readAsDataURL(blob);
  });
}
export async function exportBundle(hass) {
  const map=await command(hass,"export");const assets={};let total=0;
  for(const id of referenced(map)) {
    const blob=await readAsset(hass,id);total+=blob.size;
    if(total>MAX_IMAGE_BYTES)throw new Error("Portable export exceeds 20 MiB of images; use configuration-only export");
    if(!mimeTypes.has(blob.type))throw new Error("Unsupported background image type");
    assets[id]={mime:blob.type,base64:await encode(blob)};
  }
  return {format:"bermuda-map-bundle",version:1,map,assets};
}
export async function prepareImport(hass, input) {
  const bundled=input?.format==="bermuda-map-bundle";
  if(bundled && (input.version!==1 || !input.assets || typeof input.assets!=="object" || Array.isArray(input.assets)))
    throw new Error("Unsupported map bundle");
  const map=clone(bundled?input.map:input);
  if(!map || !Array.isArray(map.floors))throw new Error("Missing floor list");
  const images=new Map();let total=0;
  if(bundled) {
    const ids=referenced(map);
    if(ids.length>8 || Object.keys(input.assets).length>8)throw new Error("Too many bundled backgrounds");
    for(const id of ids) {
      const asset=input.assets[id];
      if(!/^[a-f0-9]{32}$/.test(id) || !asset || !mimeTypes.has(asset.mime) ||
        typeof asset.base64!=="string" || !/^[A-Za-z0-9+/]*={0,2}$/.test(asset.base64) || asset.base64.length%4)
        throw new Error("Invalid bundled image");
      const estimated=asset.base64.length/4*3;
      if(estimated>10*1024*1024+2 || total+estimated>MAX_IMAGE_BYTES+2*ids.length)throw new Error("Bundled images exceed size limit");
      const binary=atob(asset.base64);total+=binary.length;
      if(binary.length>10*1024*1024 || total>MAX_IMAGE_BYTES)throw new Error("Bundled images exceed size limit");
      images.set(id,new Blob([Uint8Array.from(binary,c=>c.charCodeAt(0))],{type:asset.mime}));
    }
  }
  // Validate geometry/settings before uploading anything. Asset bytes are checked by HA on upload.
  const validation=clone(map);
  if(bundled)for(const floor of validation.floors)floor.background=null;
  await command(hass,"import",{map:validation,apply:false});
  return {map,images,bundled};
}
export async function applyImport(hass, prepared, expectedRevision, contextValid=()=>true) {
  const map=clone(prepared.map);const ids=new Map();
  try {
    for(const [oldId,blob] of prepared.images) {
      if(!contextValid())throw new Error("Import cancelled after user/navigation change");
      const asset=await upload(hass,blob);ids.set(oldId,asset.asset_id);
    }
    if(!contextValid())throw new Error("Import cancelled after user/navigation change");
    for(const floor of map.floors)if(floor.background&&ids.has(floor.background.asset_id))
      floor.background.asset_id=ids.get(floor.background.asset_id);
    return await command(hass,"import",{map,apply:true,expected_revision:expectedRevision});
  } catch(error) {
    // Only remove newly uploaded, unreferenced files. The server refuses in-use assets.
    if(contextValid())await Promise.allSettled([...ids.values()].map(id=>hass.fetchWithAuth(
      `/api/bermuda_map/assets/${encodeURIComponent(id)}`,{method:"DELETE"})));
    throw error;
  }
}
