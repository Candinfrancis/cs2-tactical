interface MapFloorplanSvgProps {
  mapSlug: string;
}

/**
 * Schematic top-down architectural floorplans aligned to the 0..100 normalized
 * callout coordinates in data/maps/{mirage,inferno}.json.
 * High-contrast dark theme designed for instant 2nd-monitor readability.
 */
export function MapFloorplanSvg({ mapSlug }: MapFloorplanSvgProps) {
  if (mapSlug === 'mirage') {
    return (
      <g className="pointer-events-none">
        {/* Main playable floor areas */}
        <g fill="#162032" stroke="#334155" strokeWidth="0.65" strokeLinejoin="round">
          {/* T Spawn + Alley */}
          <rect x="78" y="25" width="16" height="28" rx="1.5" />
          {/* Top Mid -> Mid -> Short -> Underpass */}
          <polygon points="78,34 78,48 63,50 40,51 40,42 64,38" />
          {/* Window / Sniper's Nest */}
          <rect x="36" y="42" width="11" height="10" rx="1" fill="#1b2840" />
          {/* Short / Catwalk to B */}
          <polygon points="48,42 48,30 33,30 33,38 42,38 42,42" />
          {/* Underpass */}
          <rect x="47" y="31" width="14" height="7" rx="1" fill="#121a29" strokeDasharray="1.5 1" />
          {/* Connector */}
          <polygon points="49,50 56,50 55,61 48,61" />
          {/* Jungle */}
          <rect x="39" y="55" width="11" height="12" rx="1" />
          {/* A Ramp */}
          <polygon points="79,52 79,68 65,68 65,59 73,59 73,52" />
          {/* Palace */}
          <polygon points="82,68 82,87 63,87 63,79 75,79 75,68" fill="#182235" />
          {/* A Bomb Site */}
          <polygon points="42,61 65,61 65,83 41,83 41,72" fill="#1c273b" />
          {/* CT Spawn + Ticket */}
          <polygon points="20,62 41,62 41,82 22,82 22,72" />
          {/* Market / Kitchen */}
          <rect x="17" y="34" width="13" height="28" rx="1" />
          {/* B Site */}
          <rect x="16" y="13" width="22" height="21" rx="1.5" fill="#1c273b" />
          {/* B Apartments */}
          <polygon points="38,13 78,13 78,25 70,25 70,21 38,21" />
        </g>

        {/* Key cover obstacles (boxes, van, pillars) */}
        <g fill="#2b3a55" stroke="#475569" strokeWidth="0.4">
          {/* Tetris */}
          <rect x="60" y="65.5" width="4" height="4.5" rx="0.4" />
          {/* Stairs */}
          <rect x="51.5" y="61.5" width="4" height="4.5" rx="0.4" />
          {/* Default A Box */}
          <rect x="55" y="72.5" width="4" height="4" rx="0.4" />
          {/* Firebox / Double */}
          <rect x="51" y="76" width="3.5" height="3.5" rx="0.4" />
          {/* Triple Box */}
          <rect x="48" y="70.5" width="3.5" height="4" rx="0.4" />
          {/* Ticket Booth */}
          <rect x="36.5" y="76.5" width="3.5" height="4" rx="0.4" />
          {/* B Van */}
          <rect x="29" y="22.5" width="4.5" height="2.8" rx="0.5" />
          {/* B Site Pillar / Default */}
          <rect x="22" y="21" width="4.5" height="4" rx="0.4" />
          {/* Top Mid Boxes */}
          <rect x="69" y="40.5" width="3.5" height="3.5" rx="0.4" />
        </g>

        {/* Bombsite Zone Highlights */}
        <g>
          <rect
            x="47"
            y="67"
            width="14"
            height="13"
            rx="1.2"
            fill="rgba(245, 158, 11, 0.09)"
            stroke="rgba(245, 158, 11, 0.45)"
            strokeWidth="0.45"
            strokeDasharray="1.5 1"
          />
          <text x="54" y="70.2" textAnchor="middle" fill="rgba(245, 158, 11, 0.55)" fontSize="2.8" fontWeight="800" fontFamily="monospace">
            A SITE
          </text>

          <rect
            x="18.5"
            y="16"
            width="13"
            height="12"
            rx="1.2"
            fill="rgba(245, 158, 11, 0.09)"
            stroke="rgba(245, 158, 11, 0.45)"
            strokeWidth="0.45"
            strokeDasharray="1.5 1"
          />
          <text x="25" y="19.3" textAnchor="middle" fill="rgba(245, 158, 11, 0.55)" fontSize="2.8" fontWeight="800" fontFamily="monospace">
            B SITE
          </text>

          <text x="59" y="46.5" textAnchor="middle" fill="rgba(148, 163, 184, 0.35)" fontSize="2.6" fontWeight="700" fontFamily="monospace">
            MID
          </text>
        </g>
      </g>
    );
  }

  if (mapSlug === 'inferno') {
    return (
      <g className="pointer-events-none">
        {/* Main playable floor areas */}
        <g fill="#162032" stroke="#334155" strokeWidth="0.65" strokeLinejoin="round">
          {/* T Spawn */}
          <rect x="6" y="62" width="17" height="22" rx="1.5" />
          {/* T Ramp / Mid entrance */}
          <polygon points="23,66 36,61 36,72 23,76" />
          {/* Banana Corridor */}
          <polygon points="28,63 34,42 42,29 50,32 43,47 36,64" />
          {/* B Bomb Site + Coffins / Church */}
          <polygon points="36,12 58,12 58,31 38,31" fill="#1c273b" />
          {/* CT Spawn + CT B + Speed / Arch link */}
          <polygon points="58,18 76,18 76,36 62,36 58,28" />
          {/* Mid */}
          <polygon points="36,61 59,58 59,69 36,71" />
          {/* Second Mid */}
          <polygon points="23,76 58,76 58,84 23,84" />
          {/* Mid-to-2ndMid connector */}
          <rect x="44" y="69" width="6" height="7" />
          {/* Boiler */}
          <rect x="57" y="64" width="8" height="9" rx="0.8" fill="#1b2840" />
          {/* Long A + Arch */}
          <polygon points="57,58 67,44 76,36 80,42 73,53 64,61" />
          {/* Library */}
          <rect x="78" y="38" width="13" height="14" rx="1" />
          {/* Short A */}
          <polygon points="62,60 76,58 76,69 62,69" />
          {/* Moto */}
          <rect x="73" y="49" width="10" height="9" rx="0.8" />
          {/* A Bomb Site + Pit + Graveyard */}
          <polygon points="74,56 92,56 92,79 73,79" fill="#1c273b" />
          {/* Apartments A + Balcony */}
          <polygon points="58,75 79,75 79,85 58,85" fill="#182235" />
        </g>

        {/* Key cover obstacles */}
        <g fill="#2b3a55" stroke="#475569" strokeWidth="0.4">
          {/* Fountain */}
          <circle cx="48" cy="22" r="2.6" />
          {/* Newbox */}
          <rect x="40.5" y="19.5" width="3.5" height="3.5" rx="0.4" />
          {/* Coffins */}
          <rect x="48" y="12.5" width="5" height="2.8" rx="0.4" />
          {/* Half Wall / Car */}
          <rect x="43" y="34" width="4.5" height="2.2" rx="0.4" />
          {/* A Site Default Boxes */}
          <rect x="78" y="63" width="4" height="4" rx="0.4" />
          {/* Pit wall */}
          <rect x="83" y="70" width="5.5" height="5" rx="0.4" />
        </g>

        {/* Bombsite Zone Highlights */}
        <g>
          <rect
            x="40"
            y="16"
            width="14"
            height="12"
            rx="1.2"
            fill="rgba(245, 158, 11, 0.09)"
            stroke="rgba(245, 158, 11, 0.45)"
            strokeWidth="0.45"
            strokeDasharray="1.5 1"
          />
          <text x="47" y="19.2" textAnchor="middle" fill="rgba(245, 158, 11, 0.55)" fontSize="2.8" fontWeight="800" fontFamily="monospace">
            B SITE
          </text>

          <rect
            x="75"
            y="59"
            width="14"
            height="14"
            rx="1.2"
            fill="rgba(245, 158, 11, 0.09)"
            stroke="rgba(245, 158, 11, 0.45)"
            strokeWidth="0.45"
            strokeDasharray="1.5 1"
          />
          <text x="82" y="62.2" textAnchor="middle" fill="rgba(245, 158, 11, 0.55)" fontSize="2.8" fontWeight="800" fontFamily="monospace">
            A SITE
          </text>

          <text x="47" y="65.5" textAnchor="middle" fill="rgba(148, 163, 184, 0.35)" fontSize="2.5" fontWeight="700" fontFamily="monospace">
            MID
          </text>
        </g>
      </g>
    );
  }

  if (mapSlug === 'overpass') {
    return (
      <g className="pointer-events-none">
        <g fill="#162032" stroke="#334155" strokeWidth="0.65" strokeLinejoin="round">
          <rect x="36" y="82" width="18" height="14" rx="1.5" />
          <rect x="28" y="62" width="20" height="16" rx="1.5" />
          <rect x="16" y="30" width="12" height="36" rx="1.2" />
          <rect x="38" y="40" width="14" height="18" rx="1.2" />
          <rect x="26" y="13" width="22" height="18" rx="1.5" fill="#1c273b" />
          <rect x="46" y="16" width="14" height="14" rx="1" />
          <rect x="51" y="48" width="12" height="14" rx="1" />
          <rect x="60" y="27" width="20" height="20" rx="1.5" fill="#1c273b" />
          <polygon points="70,47 82,56 80,68 68,62" />
        </g>
        <g>
          <rect x="28" y="16" width="14" height="12" rx="1.2" fill="rgba(245, 158, 11, 0.09)" stroke="rgba(245, 158, 11, 0.45)" strokeWidth="0.45" strokeDasharray="1.5 1" />
          <text x="35" y="23" textAnchor="middle" fill="rgba(245, 158, 11, 0.55)" fontSize="2.8" fontWeight="800" fontFamily="monospace">A SITE</text>
          <rect x="62" y="30" width="14" height="12" rx="1.2" fill="rgba(245, 158, 11, 0.09)" stroke="rgba(245, 158, 11, 0.45)" strokeWidth="0.45" strokeDasharray="1.5 1" />
          <text x="69" y="37" textAnchor="middle" fill="rgba(245, 158, 11, 0.55)" fontSize="2.8" fontWeight="800" fontFamily="monospace">B SITE</text>
        </g>
      </g>
    );
  }

  if (mapSlug === 'cobblestone') {
    return (
      <g className="pointer-events-none">
        <g fill="#162032" stroke="#334155" strokeWidth="0.65" strokeLinejoin="round">
          <rect x="40" y="82" width="20" height="14" rx="1.5" />
          <rect x="42" y="10" width="20" height="12" rx="1.5" />
          <rect x="16" y="22" width="22" height="20" rx="1.5" fill="#1c273b" />
          <rect x="18" y="45" width="12" height="24" rx="1.2" />
          <rect x="39" y="40" width="14" height="18" rx="1.2" />
          <rect x="50" y="48" width="16" height="16" rx="1.2" />
          <rect x="72" y="44" width="12" height="26" rx="1.2" />
          <rect x="62" y="20" width="22" height="18" rx="1.5" fill="#1c273b" />
        </g>
        <g>
          <rect x="19" y="25" width="14" height="12" rx="1.2" fill="rgba(245, 158, 11, 0.09)" stroke="rgba(245, 158, 11, 0.45)" strokeWidth="0.45" strokeDasharray="1.5 1" />
          <text x="26" y="32" textAnchor="middle" fill="rgba(245, 158, 11, 0.55)" fontSize="2.8" fontWeight="800" fontFamily="monospace">B SITE</text>
          <rect x="65" y="23" width="14" height="12" rx="1.2" fill="rgba(245, 158, 11, 0.09)" stroke="rgba(245, 158, 11, 0.45)" strokeWidth="0.45" strokeDasharray="1.5 1" />
          <text x="72" y="30" textAnchor="middle" fill="rgba(245, 158, 11, 0.55)" fontSize="2.8" fontWeight="800" fontFamily="monospace">A SITE</text>
        </g>
      </g>
    );
  }

  return null;
}
