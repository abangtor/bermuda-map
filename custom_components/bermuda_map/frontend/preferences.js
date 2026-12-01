// Browser-local UI preferences only. Never persist maps, readings or editing drafts.
export function preferenceKey(userId, entryId){
  return `bermuda-map:ui:v1:${encodeURIComponent(userId)}:${encodeURIComponent(entryId)}`;
}
export function cleanPreferences(value){
  const result={open:{}};
  if(!value||typeof value!=="object"||Array.isArray(value))return result;
  for(const key of ["snap","angleLock","controlsOverride"])if(typeof value[key]==="boolean")result[key]=value[key];
  if(value.open&&typeof value.open==="object"&&!Array.isArray(value.open)){
    for(const [key,open] of Object.entries(value.open).slice(0,256))if(key.length<=256&&typeof open==="boolean")Object.defineProperty(result.open,key,{value:open,enumerable:true,writable:true,configurable:true});
  }
  return result;
}
export function readPreferences(key){
  try{return cleanPreferences(JSON.parse(localStorage.getItem(key)));}catch{return cleanPreferences(null);}
}
export function writePreferences(key,value){
  try{localStorage.setItem(key,JSON.stringify(cleanPreferences(value)));}catch{/* Private mode/quota/storage policy: editing must keep working. */}
}
