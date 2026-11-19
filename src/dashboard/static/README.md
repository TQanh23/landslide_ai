# Static files of the m16_2 test dashboard

Leaflet 1.9.3 (BSD 2-Clause, `leaflet_LICENSE.txt`), the version folium 0.20.0 uses, from
`https://cdn.jsdelivr.net/npm/leaflet@1.9.3/dist/`. Served by Streamlit static serving at `/app/static/` so the map
needs no CDN. SRI: `leaflet.js` sha256-WBkoXOwTeyKclOHuWtc+i2uENFpDZ9YPdf5Hf+D7ewM=,
`leaflet.css` sha256-kLaT2GOSpHechhsozzB+flnD+zUyjE2LlfWPgU04xyI= (equal to the published 1.9.3 values).

jQuery 3.7.1 (MIT, header of the file), the version folium 0.20.0 uses (its map script calls `$`), from
`https://code.jquery.com/jquery-3.7.1.min.js`. SRI: sha256-/JqT3SQfawRcv/BIHPThkBvs0OEvtFFmqPF/lYI/Cxo= (equal to the
published value). Bootstrap and awesome-markers of folium are not loaded: the map uses no icon markers.
