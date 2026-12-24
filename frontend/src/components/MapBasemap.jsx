import { TileLayer } from 'react-leaflet'

const BASEMAP_OPTIONS = [
  { id: 'satellite', label: 'Satellite' },
  { id: 'street', label: 'Street' },
  { id: 'osm', label: 'OSM' },
]

export function MapBasemapLayers({ mode = 'satellite' }) {
  if (mode === 'street') {
    return (
      <TileLayer
        key="esri-street"
        attribution="Tiles &copy; Esri"
        url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
      />
    )
  }

  if (mode === 'osm') {
    return (
      <TileLayer
        key="osm-standard"
        attribution="&copy; OpenStreetMap contributors"
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
    )
  }

  // Default: Esri Satellite Hybrid (3 stacked free layers, zero API key)
  return (
    <>
      <TileLayer
        key="esri-world-imagery"
        attribution="Imagery &copy; Esri, Maxar, Earthstar Geographics"
        url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        zIndex={1}
      />
      <TileLayer
        key="esri-world-transportation"
        pane="overlayPane"
        opacity={0.75}
        url="https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}"
        zIndex={10}
      />
      <TileLayer
        key="esri-world-labels"
        pane="overlayPane"
        url="https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"
        zIndex={20}
      />
    </>
  )
}

export function MapBasemapSwitcher({ mode, onChange, className = '' }) {
  return (
    <div
      role="group"
      aria-label="Map basemap style"
      className={`spatial-pill inline-flex items-center gap-0.5 rounded-full p-1 print:hidden ${className}`}
    >
      {BASEMAP_OPTIONS.map((opt) => {
        const active = mode === opt.id
        return (
          <button
            key={opt.id}
            type="button"
            onClick={() => onChange(opt.id)}
            aria-pressed={active}
            className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
              active
                ? 'bg-[#18181B] text-white shadow-sm dark:bg-[#F4F4F5] dark:text-[#18181B]'
                : 'text-[#374151] hover:bg-black/[0.06] hover:text-[#111315] dark:text-[#D4D4D8] dark:hover:bg-white/10 dark:hover:text-white'
            }`}
          >
            {opt.label}
          </button>
        )
      })}
    </div>
  )
}
