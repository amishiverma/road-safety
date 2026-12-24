import { useEffect } from 'react'
import { LocateFixed, Minus, Plus } from 'lucide-react'
import { useMap } from 'react-leaflet'

export function RecenterMap({ center, zoom }) {
  const map = useMap()

  useEffect(() => {
    if (!center || center.length !== 2) return
    const [lat, lon] = center
    if (Number.isFinite(lat) && Number.isFinite(lon)) {
      map.setView([lat, lon], zoom ?? map.getZoom(), { animate: true })
    }
  }, [map, center, zoom])

  return null
}

export function FitBounds({ coords, padding = [28, 28] }) {
  const map = useMap()

  useEffect(() => {
    if (!Array.isArray(coords) || coords.length === 0) return
    const valid = coords.filter(
      (pt) => Array.isArray(pt) && pt.length === 2 && Number.isFinite(pt[0]) && Number.isFinite(pt[1]),
    )
    if (valid.length === 0) return
    if (valid.length === 1) {
      map.setView(valid[0], 14, { animate: true })
      return
    }
    map.fitBounds(valid, { padding, maxZoom: 15, animate: true })
  }, [map, coords, padding])

  return null
}

export function SpatialZoomControls({ fitCoords }) {
  const map = useMap()

  function handleRecenter() {
    if (Array.isArray(fitCoords) && fitCoords.length > 1) {
      map.fitBounds(fitCoords, { padding: [44, 44], maxZoom: 15, animate: true })
    }
  }

  return (
    <div className="pointer-events-auto absolute bottom-5 right-5 z-[450] flex flex-col gap-2 print:hidden">
      <button
        type="button"
        onClick={() => map.zoomIn()}
        aria-label="Zoom in"
        className="spatial-pill flex h-10 w-10 items-center justify-center rounded-full text-[#161618] transition hover:scale-105 dark:text-[#F4F4F5]"
      >
        <Plus className="h-4 w-4" />
      </button>
      <button
        type="button"
        onClick={() => map.zoomOut()}
        aria-label="Zoom out"
        className="spatial-pill flex h-10 w-10 items-center justify-center rounded-full text-[#161618] transition hover:scale-105 dark:text-[#F4F4F5]"
      >
        <Minus className="h-4 w-4" />
      </button>
      <button
        type="button"
        onClick={handleRecenter}
        aria-label="Recenter corridor"
        title="Recenter corridor"
        className="spatial-pill flex h-10 w-10 items-center justify-center rounded-full text-[#D95D39] transition hover:scale-105"
      >
        <LocateFixed className="h-4 w-4" />
      </button>
    </div>
  )
}
