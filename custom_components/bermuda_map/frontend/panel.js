import {BermudaMapView} from "./view.js";
if (!customElements.get("bermuda-map-panel")) customElements.define("bermuda-map-panel", class extends BermudaMapView {});
