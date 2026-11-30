import {BermudaMapView} from "./view.js";
if (!customElements.get("bermuda-map-card")) customElements.define("bermuda-map-card", class extends BermudaMapView {
  constructor(){super();this.readOnly=true;}
  setConfig(config){this.config=config;this.floorId=config.floor_id ?? this.floorId;this.render();}
  getCardSize(){return 7;}
  static getStubConfig(){return {type:"custom:bermuda-map-card"};}
});
window.customCards=window.customCards??[];
if (!window.customCards.some(c=>c.type==="bermuda-map-card")) window.customCards.push({
  type:"bermuda-map-card",name:"Bermuda Map",description:"Local Bluetooth floor plan with uncertainty"});
