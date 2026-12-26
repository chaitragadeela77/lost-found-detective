import { useEffect, useRef, useState } from 'react'
import { APIProvider, AdvancedMarker, Map, Pin, useMap, useMapsLibrary } from '@vis.gl/react-google-maps'
import { LocateFixed, MapPin } from 'lucide-react'
import { Button, Input } from '@/components/ui'
import { CAMPUS_CONFIG } from '@/config/campus'
import { cn } from '@/lib/cn'
import { env } from '@/lib/env'

export interface LocationValue {
  lat: number | null
  lng: number | null
  placeName: string
}

interface CampusLocationPickerProps {
  value: LocationValue
  onChange: (next: LocationValue) => void
  error?: string
}

function CampusPlacesSearch({
  onSelect,
}: {
  onSelect: (coords: { lat: number; lng: number; name: string }) => void
}) {
  const map = useMap()
  const placesLibrary = useMapsLibrary('places')
  const containerRef = useRef<HTMLDivElement>(null)
  const onSelectRef = useRef(onSelect)
  onSelectRef.current = onSelect

  useEffect(() => {
    if (!placesLibrary || !containerRef.current) return

    const PlaceAutocompleteCtor = (
      placesLibrary as unknown as {
        PlaceAutocompleteElement: new (options?: {
          locationRestriction?: google.maps.LatLngBoundsLiteral
        }) => HTMLElement
      }
    ).PlaceAutocompleteElement

    if (!PlaceAutocompleteCtor) return

    const autocomplete = new PlaceAutocompleteCtor({
      locationRestriction: CAMPUS_CONFIG.bounds,
    })
    autocomplete.className = 'w-full'
    containerRef.current.appendChild(autocomplete)

    const handleSelect = async (event: Event) => {
      const place = (
        event as unknown as {
          place?: {
            fetchFields: (opts: { fields: string[] }) => Promise<void>
            location?: { lat: () => number; lng: () => number }
            displayName?: string
            formattedAddress?: string
          }
        }
      ).place
      if (!place) return
      await place.fetchFields({ fields: ['location', 'displayName', 'formattedAddress'] })
      if (!place.location) return

      const lat = place.location.lat()
      const lng = place.location.lng()
      const name = place.displayName || place.formattedAddress || 'Selected campus spot'

      onSelectRef.current({ lat, lng, name })
      if (map) {
        map.panTo({ lat, lng })
        map.setZoom(17)
      }
    }

    autocomplete.addEventListener('gmp-select', handleSelect)

    return () => {
      autocomplete.removeEventListener('gmp-select', handleSelect)
      if (containerRef.current) {
        containerRef.current.innerHTML = ''
      }
    }
  }, [map, placesLibrary])

  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium text-ink">Search campus places</span>
      <div
        ref={containerRef}
        className="min-h-11 rounded-[var(--radius-control)] border border-border-strong bg-surface p-1"
      />
    </div>
  )
}

export function CampusLocationPicker({ value, onChange, error }: CampusLocationPickerProps) {
  const [locating, setLocating] = useState(false)
  const [geoError, setGeoError] = useState<string | null>(null)

  const hasMapsKey =
    Boolean(env.googleMapsApiKey) && env.googleMapsApiKey !== 'replace_me'

  const markerPosition = {
    lat: value.lat ?? CAMPUS_CONFIG.center.lat,
    lng: value.lng ?? CAMPUS_CONFIG.center.lng,
  }

  const handleUseMyLocation = () => {
    if (!navigator.geolocation) {
      setGeoError('Geolocation is not supported by your browser.')
      return
    }
    setGeoError(null)
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false)
        onChange({
          lat: Number(pos.coords.latitude.toFixed(6)),
          lng: Number(pos.coords.longitude.toFixed(6)),
          placeName: value.placeName || 'Near my current location',
        })
      },
      () => {
        setLocating(false)
        setGeoError('Location permission denied. Pick a campus landmark or enter an area below.')
      },
      { enableHighAccuracy: true, timeout: 8000 },
    )
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Landmark shortcuts from campus config */}
      <div className="flex flex-col gap-2">
        <span className="text-sm font-medium text-ink">Campus landmarks</span>
        <div className="flex flex-wrap gap-2">
          {CAMPUS_CONFIG.landmarks.map((lm) => {
            const active =
              value.placeName === lm.areaLabel && value.lat === lm.lat && value.lng === lm.lng
            return (
              <button
                key={lm.id}
                type="button"
                onClick={() =>
                  onChange({ lat: lm.lat, lng: lm.lng, placeName: lm.areaLabel })
                }
                className={cn(
                  'inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors',
                  active
                    ? 'border-primary bg-primary-soft text-primary-text'
                    : 'border-border-strong bg-surface text-muted hover:bg-surface-subtle hover:text-ink',
                )}
              >
                <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                {lm.name}
              </button>
            )
          })}
        </div>
      </div>

      {/* Use my location */}
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          size="sm"
          variant="secondary"
          loading={locating}
          leftIcon={<LocateFixed className="h-4 w-4" />}
          onClick={handleUseMyLocation}
        >
          Use my location
        </Button>
        {value.lat !== null && value.lng !== null ? (
          <span className="text-xs text-muted">
            Pin: {value.lat.toFixed(4)}, {value.lng.toFixed(4)}
          </span>
        ) : null}
      </div>

      {geoError ? (
        <p role="alert" className="text-sm text-warning-text">
          {geoError}
        </p>
      ) : null}

      {/* Google Map with PlaceAutocompleteElement & draggable AdvancedMarker */}
      {hasMapsKey ? (
        <APIProvider apiKey={env.googleMapsApiKey}>
          <div className="flex flex-col gap-3">
            <CampusPlacesSearch
              onSelect={({ lat, lng, name }) =>
                onChange({ lat, lng, placeName: name })
              }
            />
            <div className="h-64 w-full overflow-hidden rounded-[var(--radius-card)] border border-border">
              <Map
                defaultCenter={markerPosition}
                center={markerPosition}
                defaultZoom={CAMPUS_CONFIG.defaultZoom}
                mapId={env.googleMapsMapId}
                gestureHandling="greedy"
                disableDefaultUI={false}
                onClick={(event) => {
                  const latLng = event.detail.latLng
                  if (latLng) {
                    onChange({
                      lat: Number(latLng.lat.toFixed(6)),
                      lng: Number(latLng.lng.toFixed(6)),
                      placeName: value.placeName || 'Pinned campus location',
                    })
                  }
                }}
              >
                <AdvancedMarker
                  position={markerPosition}
                  draggable
                  title="Drag to adjust item location"
                  onDragEnd={(event) => {
                    const latLng = event.latLng
                    if (latLng) {
                      onChange({
                        lat: Number(latLng.lat().toFixed(6)),
                        lng: Number(latLng.lng().toFixed(6)),
                        placeName: value.placeName || 'Pinned campus location',
                      })
                    }
                  }}
                >
                  <Pin background="#4F46E5" glyphColor="#FFFFFF" borderColor="#312E81" />
                </AdvancedMarker>
              </Map>
            </div>
            <p className="text-xs text-muted">
              Drag the pin or tap the map to adjust the spot. Only the rough area label is shown in
              public browse results.
            </p>
          </div>
        </APIProvider>
      ) : (
        <div className="rounded-[var(--radius-card)] border border-dashed border-border-strong bg-surface-subtle/50 p-4 text-xs text-muted">
          Interactive Google Map will appear once{' '}
          <code className="font-mono text-ink">VITE_GOOGLE_MAPS_API_KEY</code> is set in{' '}
          <code className="font-mono text-ink">/frontend/.env</code>. You can still use landmark
          shortcuts, &ldquo;Use my location&rdquo;, and the area field below.
        </div>
      )}

      <Input
        label="Campus area or building"
        placeholder="e.g. Main Library, 2nd floor reading room"
        hint="Shown as a rough area in Browse so others can check nearby."
        value={value.placeName}
        onChange={(event) =>
          onChange({ ...value, placeName: event.target.value })
        }
        error={error}
        required
      />
    </div>
  )
}
