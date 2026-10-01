import React, { useEffect, useRef, useState, useCallback } from 'react';
import L from 'leaflet';
import wardsData from '../data/budhanilkantha_wards.json';
import boundaryData from '../data/budhanilkantha_boundary.json';
import { MapPin, Navigation, AlertOctagon, CheckCircle2 } from 'lucide-react';

// Ray-casting point-in-polygon algorithm for fast client-side ward detection
function pointInRing(pt, ring) {
  const x = pt[0], y = pt[1];
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], yi = ring[i][1];
    const xj = ring[j][0], yj = ring[j][1];
    const intersect = ((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi);
    if (intersect) inside = !inside;
  }
  return inside;
}

export function detectWardFromCoords(lat, lng) {
  const pt = [lng, lat];
  for (const feat of wardsData.features) {
    const geom = feat.geometry;
    if (geom.type === 'Polygon') {
      if (pointInRing(pt, geom.coordinates[0])) {
        return feat.properties.ward_no;
      }
    } else if (geom.type === 'MultiPolygon') {
      for (const poly of geom.coordinates) {
        if (pointInRing(pt, poly[0])) {
          return feat.properties.ward_no;
        }
      }
    }
  }
  return null;
}

export function checkInsideBudhanilkantha(lat, lng) {
  // First check if inside any of the 13 wards
  if (detectWardFromCoords(lat, lng) !== null) {
    return true;
  }
  // Check municipal boundary
  const pt = [lng, lat];
  for (const feat of boundaryData.features) {
    const geom = feat.geometry;
    if (geom.type === 'Polygon') {
      if (pointInRing(pt, geom.coordinates[0])) return true;
    } else if (geom.type === 'MultiPolygon') {
      for (const poly of geom.coordinates) {
        if (pointInRing(pt, poly[0])) return true;
      }
    }
  }
  return false;
}

// Crisp SVG map pin icon
const pinIcon = L.divIcon({
  className: 'custom-leaflet-pin',
  html: `
    <div style="transform: translate(-50%, -100%); filter: drop-shadow(0 2px 4px rgba(0,0,0,0.3));">
      <svg width="34" height="42" viewBox="0 0 24 30" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M12 0C5.37 0 0 5.37 0 12C0 20.25 10.5 29.25 11.25 29.85C11.475 30.03 11.7375 30.12 12 30.12C12.2625 30.12 12.525 30.03 12.75 29.85C13.5 29.25 24 20.25 24 12C24 5.37 18.63 0 12 0Z" fill="#DC2626" stroke="#991B1B" stroke-width="1.2"/>
        <circle cx="12" cy="11" r="5" fill="white"/>
        <circle cx="12" cy="11" r="2.5" fill="#DC2626"/>
      </svg>
    </div>
  `,
  iconSize: [34, 42],
  iconAnchor: [17, 42],
});

export default function GrievanceMap({
  initialLat = null,
  initialLng = null,
  interactive = true,
  onLocationSelect = null,
  height = null
}) {
  const mapContainerRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const markerRef = useRef(null);

  const [currentCoords, setCurrentCoords] = useState(
    initialLat && initialLng ? { lat: Number(initialLat), lng: Number(initialLng) } : null
  );
  const [detectedWard, setDetectedWard] = useState(() => (
    initialLat && initialLng ? detectWardFromCoords(Number(initialLat), Number(initialLng)) : null
  ));
  const [isInside, setIsInside] = useState(() => (
    initialLat && initialLng ? checkInsideBudhanilkantha(Number(initialLat), Number(initialLng)) : true
  ));
  const [isLocating, setIsLocating] = useState(false);

  const handlePositionUpdate = useCallback((lat, lng) => {
    setCurrentCoords({ lat, lng });
    const ward = detectWardFromCoords(lat, lng);
    const inside = checkInsideBudhanilkantha(lat, lng);
    setDetectedWard(ward);
    setIsInside(inside);

    if (onLocationSelect) {
      onLocationSelect({
        latitude: lat.toFixed(6),
        longitude: lng.toFixed(6),
        detectedWard: ward,
        isInside: inside
      });
    }
  }, [onLocationSelect]);

  useEffect(() => {
    if (!mapContainerRef.current) return;
    if (mapInstanceRef.current) return; // already initialized

    // Center on Budhanilkantha Municipality center [27.765, 85.360]
    const map = L.map(mapContainerRef.current, {
      center: [27.765, 85.360],
      zoom: 12.5,
      zoomControl: true,
      touchZoom: true,
      dragging: true,
      scrollWheelZoom: false, // avoid intercepting page scroll on mobile
    });
    mapInstanceRef.current = map;

    // Tile layer: OpenStreetMap Standard
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    }).addTo(map);

    // Add Municipality Boundary outline
    const muniLayer = L.geoJSON(boundaryData, {
      style: {
        color: '#1E3A8A',
        weight: 3,
        opacity: 0.8,
        fillColor: '#3B82F6',
        fillOpacity: 0.04,
        dashArray: '5, 5'
      }
    }).addTo(map);

    // Add Ward Boundaries with labels
    const wardsLayer = L.geoJSON(wardsData, {
      style: (feature) => ({
        color: '#2563EB',
        weight: 1.5,
        opacity: 0.7,
        fillColor: '#60A5FA',
        fillOpacity: 0.08,
      }),
      onEachFeature: (feature, layer) => {
        const wardNo = feature.properties.ward_no;
        // Tooltip label for ward number
        layer.bindTooltip(`Ward ${wardNo}`, {
          permanent: true,
          direction: 'center',
          className: 'ward-map-tooltip'
        });
      }
    }).addTo(map);

    // Fit map bounds to Budhanilkantha so entire municipality fits on screen
    const bounds = muniLayer.getBounds();
    map.fitBounds(bounds, { padding: [10, 10] });

    // Place initial marker if coordinates provided
    if (initialLat && initialLng) {
      const lat = Number(initialLat);
      const lng = Number(initialLng);
      const marker = L.marker([lat, lng], {
        icon: pinIcon,
        draggable: interactive
      }).addTo(map);
      markerRef.current = marker;

      if (interactive) {
        marker.on('dragend', (e) => {
          const pos = e.target.getLatLng();
          handlePositionUpdate(pos.lat, pos.lng);
        });
      }
    }

    // Map tap/click listener in interactive mode
    if (interactive) {
      map.on('click', (e) => {
        const { lat, lng } = e.latlng;
        if (markerRef.current) {
          markerRef.current.setLatLng([lat, lng]);
        } else {
          const marker = L.marker([lat, lng], {
            icon: pinIcon,
            draggable: true
          }).addTo(map);
          markerRef.current = marker;

          marker.on('dragend', (ev) => {
            const pos = ev.target.getLatLng();
            handlePositionUpdate(pos.lat, pos.lng);
          });
        }
        handlePositionUpdate(lat, lng);
      });
    }

    // Invalidate size on mount / window resize
    const timer = setTimeout(() => {
      map.invalidateSize();
    }, 200);

    return () => {
      clearTimeout(timer);
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  // Update marker if initialLat/initialLng change from outside
  useEffect(() => {
    if (!mapInstanceRef.current || !initialLat || !initialLng) return;
    const lat = Number(initialLat);
    const lng = Number(initialLng);
    if (markerRef.current) {
      markerRef.current.setLatLng([lat, lng]);
    } else {
      const marker = L.marker([lat, lng], {
        icon: pinIcon,
        draggable: interactive
      }).addTo(mapInstanceRef.current);
      markerRef.current = marker;
      if (interactive) {
        marker.on('dragend', (e) => {
          const pos = e.target.getLatLng();
          handlePositionUpdate(pos.lat, pos.lng);
        });
      }
    }
  }, [initialLat, initialLng, interactive, handlePositionUpdate]);

  const handleDeviceGPS = () => {
    if (!navigator.geolocation) {
      alert('Geolocation is not supported by your browser.');
      return;
    }
    setIsLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setIsLocating(false);
        const { latitude, longitude } = pos.coords;
        if (mapInstanceRef.current) {
          mapInstanceRef.current.setView([latitude, longitude], 15);
          if (markerRef.current) {
            markerRef.current.setLatLng([latitude, longitude]);
          } else {
            const marker = L.marker([latitude, longitude], {
              icon: pinIcon,
              draggable: true
            }).addTo(mapInstanceRef.current);
            markerRef.current = marker;

            marker.on('dragend', (e) => {
              const p = e.target.getLatLng();
              handlePositionUpdate(p.lat, p.lng);
            });
          }
        }
        handlePositionUpdate(latitude, longitude);
      },
      (err) => {
        setIsLocating(false);
        if (err.code === 1) { // PERMISSION_DENIED
          alert('Location permission was denied. Please allow location access in your device/browser settings, or tap directly on the map to place your pin.\n\nस्थान अनुमति अस्वीकृत गरियो। कृपया उपकरण वा ब्राउजर सेटिङहरूमा अनुमति दिनुहोस्, वा नक्सामा सिधै ट्याप गर्नुहोस्।');
        } else if (err.code === 2) { // POSITION_UNAVAILABLE
          alert('GPS location unavailable. Please check your device location services or tap directly on the map to set location.\n\nस्थान प्राप्त गर्न सकिएन। नक्सामा सिधै ट्याप गर्नुहोस्।');
        } else if (err.code === 3) { // TIMEOUT
          alert('Location request timed out. Please try again or tap directly on the map.\n\nस्थान अनुरोधको समय समाप्त भयो। कृपया पुन: प्रयास गर्नुहोस्।');
        } else {
          alert(`Location acquisition failed: ${err.message}`);
        }
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  return (
    <div className="w-full space-y-2">
      {/* Top control bar for interactive map */}
      {interactive && (
        <div className="flex items-center justify-between">
          <p className="text-xs text-slate-600 font-medium">
            Tap map to drop a pin, or drag pin to adjust location.
          </p>
          <button
            type="button"
            onClick={handleDeviceGPS}
            disabled={isLocating}
            className="flex items-center space-x-1.5 text-xs px-2.5 py-1.5 bg-[#1E3A8A] hover:bg-[#1E40AF] text-white font-medium rounded shadow-xs transition-colors shrink-0"
          >
            <Navigation className={`w-3.5 h-3.5 ${isLocating ? 'animate-spin' : ''}`} />
            <span>{isLocating ? 'Locating...' : 'Use My Current Location'}</span>
          </button>
        </div>
      )}

      {/* Map container */}
      <div
        ref={mapContainerRef}
        style={height ? { height, minHeight: height } : undefined}
        className={`w-full rounded-lg border border-slate-300 shadow-inner z-0 overflow-hidden relative ${!height ? 'h-[250px] sm:h-[350px]' : ''}`}
      />

      {/* Under Map Status Indicator */}
      {currentCoords && (
        <div className="pt-1">
          {isInside ? (
            <div className="flex items-center space-x-2 p-2.5 bg-emerald-50 border border-emerald-300 rounded text-emerald-900 text-xs shadow-xs">
              <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
              <div>
                <span className="font-bold text-emerald-900">
                  {detectedWard ? `Ward ${detectedWard}` : 'Inside Municipal Boundary'}
                </span>
                <span className="text-emerald-700 ml-2 font-mono text-[11px]">
                  ({currentCoords.lat.toFixed(6)}, {currentCoords.lng.toFixed(6)})
                </span>
                <p className="text-[11px] text-emerald-800 mt-0.5">
                  Verified inside Budhanilkantha Municipality. PostGIS polygon routing will route deterministically.
                </p>
              </div>
            </div>
          ) : (
            <div className="p-3 bg-red-50 border border-red-300 rounded text-red-900 text-xs shadow-xs space-y-1">
              <div className="flex items-center space-x-1.5 font-bold text-red-800">
                <AlertOctagon className="w-4 h-4 text-red-600 shrink-0" />
                <span>Location Outside Municipal Boundary / नगरपालिका बाहिरको स्थान</span>
              </div>
              <p className="text-red-700 leading-relaxed">
                <strong>EN:</strong> The selected location is outside Budhanilkantha Municipality. Grievances can only be registered within Budhanilkantha municipal boundaries.
              </p>
              <p className="text-red-700 leading-relaxed font-serif-civic">
                <strong>NE:</strong> छनोट गरिएको स्थान बूढानीलकण्ठ नगरपालिका बाहिर छ। उजुरीहरू बूढानीलकण्ठ नगरपालिकाको सीमाभित्र मात्र दर्ता गर्न सकिन्छ।
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
