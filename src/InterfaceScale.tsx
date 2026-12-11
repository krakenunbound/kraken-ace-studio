import { useLayoutEffect, useRef, useState } from "react";
import { getCurrentWebview } from "@tauri-apps/api/webview";

const preference = "ace-interface-scale";
const minimum = 40;
const maximum = 150;
const step = 5;

function savedScale() {
  const value = Number(localStorage.getItem(preference));
  return value >= minimum && value <= maximum && value % step === 0 ? value : 100;
}

export default function InterfaceScale() {
  const [scale, setScale] = useState(savedScale);
  const [preview, setPreview] = useState(scale);
  const dragging = useRef(false);

  useLayoutEffect(() => {
    let current = true;
    const factor = scale / 100;
    const browserZoom = () => {
      if (current) document.documentElement.style.zoom = String(factor);
    };
    if ("__TAURI_INTERNALS__" in window) {
      void getCurrentWebview().setZoom(factor).then(() => {
        if (current) document.documentElement.style.removeProperty("zoom");
      }).catch(browserZoom);
    } else {
      browserZoom();
    }
    localStorage.setItem(preference, String(scale));
    return () => { current = false; };
  }, [scale]);

  return <div className="interface-scale">
    <label>UI scale<input type="range" min={minimum} max={maximum} step={step} value={preview}
      aria-label="Interface scale" aria-valuetext={preview + "%"}
      onPointerDown={event => { dragging.current = true; event.currentTarget.setPointerCapture(event.pointerId); }}
      onChange={event => {
        const value = event.currentTarget.valueAsNumber;
        setPreview(value);
        if (!dragging.current) setScale(value);
      }}
      onPointerUp={event => { dragging.current = false; setScale(event.currentTarget.valueAsNumber); }}
      onLostPointerCapture={() => { if (dragging.current) { dragging.current = false; setPreview(scale); } }}
    /></label>
    <button type="button" title="Reset interface scale to 100%" aria-label="Reset interface scale to 100%"
      onClick={() => { setPreview(100); setScale(100); }}>{preview}%</button>
  </div>;
}
