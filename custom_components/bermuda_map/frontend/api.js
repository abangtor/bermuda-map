import {actionIcon, iconForLabel} from "./icons.js";
export const clone = value => structuredClone(value);
export async function command(hass, action, data = {}) {
  return hass.callWS({type: "bermuda_map/command", action, data});
}
export async function readAsset(hass, id) {
  const response = await hass.fetchWithAuth(`/api/bermuda_map/assets/${encodeURIComponent(id)}`);
  if (!response.ok) throw new Error(`Image read failed (${response.status})`);
  return response.blob();
}
export async function imageBlob(hass, id) {
  return URL.createObjectURL(await readAsset(hass,id));
}
export async function upload(hass, file) {
  if (file.size > 10 * 1024 * 1024) throw new Error("Image exceeds 10 MiB");
  const response = await hass.fetchWithAuth("/api/bermuda_map/assets", {method: "POST", body: file});
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}
export function download(name, value) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], {type: "application/json"}));
  const anchor = document.createElement("a"); anchor.href = url; anchor.download = name; anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "text") node.textContent = String(value);
    else if (key === "checked") node.checked = Boolean(value);
    else if (key === "value") node.value = value;
    else if (key === "disabled") node.disabled = Boolean(value);
    else node.setAttribute(key, String(value));
  }
  for (const child of children) node.append(child);
  return node;
}
export function button(text, action, attrs = {}) {
  const {icon:iconName,...rest}=attrs;
  const node=el("button",{onclick:action,title:text,"aria-label":text,...rest});
  const icon=actionIcon(iconName??iconForLabel(text));if(icon)node.append(icon);
  node.append(el("span",{text}));return node;
}
export function select(options, value, change) {
  const node = el("select", {onchange: event => change(event.target.value)});
  for (const option of options) {
    const [v, label] = Array.isArray(option) ? option : [option, option];
    node.append(el("option", {value: v, text: label}));
  }
  node.value = value ?? ""; return node;
}
export function field(label, value, change, type = "text", attrs = {}) {
  const input = el("input", {type, value: value ?? "", ...attrs, onchange: event => {
    const number = Number(event.target.value);
    if (type === "number" && !Number.isFinite(number)) return;
    change(type === "number" ? number : event.target.value);
  }});
  return el("label", {class: "field"}, [el("span", {text: label}), input]);
}
