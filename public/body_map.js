/**
 * Anatomical Front & Back SVG Body Map for Personal Trainer.
 * Maps all tracked muscle groups to symmetrical clickable vector regions
 * using a two-axis visual encoding:
 *   1. Color Hue = Pure biological soreness/recovery (fresh, recovering, resting)
 *   2. Diagonal Hatch (///) + Fresh Shade = Weekly set volume tier (priority, nearly_done, done)
 */
(function () {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const VIEWBOX = "0 0 240 456";
  const MID_X = 120;

  /**
   * Mirrors an array of SVG path command tuples across x = MID_X (120).
   * Command tuple format: ["M", x, y], ["L", x, y], ["Q", x1, y1, x, y], ["C", x1, y1, x2, y2, x, y], ["Z"]
   */
  function commandsToPath(cmds, mirror) {
    return cmds
      .map(seg => {
        const op = seg[0];
        if (op === "Z") return "Z";
        const nums = [];
        for (let i = 1; i < seg.length; i += 2) {
          const rawX = seg[i];
          const y = seg[i + 1];
          const x = mirror ? Math.round((MID_X * 2 - rawX) * 10) / 10 : rawX;
          nums.push(`${x} ${y}`);
        }
        return `${op} ${nums.join(" ")}`;
      })
      .join(" ");
  }

  function bilateral(cmds) {
    return [commandsToPath(cmds, false), commandsToPath(cmds, true)];
  }

  /**
   * Builds a single closed midline-symmetric path from left-side commands
   * running from top-midline down to bottom-midline.
   */
  function symmetricCenterPath(leftHalfPoints) {
    if (!leftHalfPoints.length) return "";
    const parts = [`M ${leftHalfPoints[0][0]} ${leftHalfPoints[0][1]}`];
    for (let i = 1; i < leftHalfPoints.length; i++) {
      parts.push(`L ${leftHalfPoints[i][0]} ${leftHalfPoints[i][1]}`);
    }
    for (let i = leftHalfPoints.length - 1; i >= 0; i--) {
      const mx = Math.round((MID_X * 2 - leftHalfPoints[i][0]) * 10) / 10;
      parts.push(`L ${mx} ${leftHalfPoints[i][1]}`);
    }
    parts.push("Z");
    return parts.join(" ");
  }

  // Shared neutral anatomical silhouette parts (head, forearms/hands, knees/feet)
  const HEAD_SILHOUETTE = [
    commandsToPath([
      ["M", 120, 14],
      ["C", 106, 14, 99, 25, 100, 40],
      ["C", 101, 53, 108, 63, 120, 64],
      ["C", 132, 63, 139, 53, 140, 40],
      ["C", 141, 25, 134, 14, 120, 14],
      ["Z"]
    ], false)
  ];

  const FRONT_NECK_SILHOUETTE = [
    commandsToPath([
      ["M", 109, 61],
      ["C", 109, 70, 106, 78, 98, 84],
      ["L", 142, 84],
      ["C", 134, 78, 131, 70, 131, 61],
      ["Z"]
    ], false)
  ];

  const BACK_NECK_SILHOUETTE = [
    commandsToPath([
      ["M", 109, 61],
      ["L", 108, 72],
      ["L", 132, 72],
      ["L", 131, 61],
      ["Z"]
    ], false)
  ];

  const FOREARMS_HANDS_SILHOUETTE = [
    ...bilateral([
      ["M", 53, 187],
      ["L", 70, 189],
      ["C", 67, 211, 60, 231, 53, 247],
      ["C", 54, 256, 52, 269, 46, 276],
      ["C", 41, 279, 36, 274, 36, 266],
      ["C", 35, 257, 38, 250, 41, 244],
      ["C", 44, 224, 47, 204, 53, 187],
      ["Z"]
    ])
  ];

  const FRONT_LOWER_LEGS_SILHOUETTE = [
    ...bilateral([
      ["M", 84, 338],
      ["L", 108, 338],
      ["C", 109, 354, 108, 376, 104, 402],
      ["L", 102, 424],
      ["C", 104, 433, 106, 441, 104, 446],
      ["L", 80, 446],
      ["C", 79, 440, 84, 433, 89, 424],
      ["L", 87, 402],
      ["C", 81, 377, 81, 355, 84, 338],
      ["Z"]
    ])
  ];

  const BACK_KNEES_FEET_SILHOUETTE = [
    // Popliteal knee band
    ...bilateral([
      ["M", 84, 337],
      ["L", 108, 337],
      ["L", 107, 349],
      ["L", 85, 349],
      ["Z"]
    ]),
    // Achilles, ankle & heel
    ...bilateral([
      ["M", 88, 415],
      ["L", 101, 415],
      ["L", 102, 432],
      ["C", 103, 440, 102, 446, 95, 446],
      ["C", 87, 446, 85, 440, 87, 432],
      ["Z"]
    ])
  ];

  const BODY_VIEWS = {
    front: {
      label: "Front",
      silhouettes: [
        ...HEAD_SILHOUETTE,
        ...FRONT_NECK_SILHOUETTE,
        ...FOREARMS_HANDS_SILHOUETTE,
        ...FRONT_LOWER_LEGS_SILHOUETTE
      ],
      muscles: [
        {
          name: "Front Delts",
          paths: bilateral([
            ["M", 85, 86],
            ["L", 73, 88],
            ["C", 70, 99, 69, 111, 70, 123],
            ["C", 74, 121, 77, 119, 79, 116],
            ["C", 81, 104, 83, 94, 85, 86],
            ["Z"]
          ])
        },
        {
          name: "Side Delts",
          paths: bilateral([
            ["M", 71, 88],
            ["C", 61, 91, 56, 101, 56, 115],
            ["C", 56, 121, 59, 126, 63, 127],
            ["C", 65, 126, 67, 125, 68, 124],
            ["C", 67, 112, 68, 100, 71, 88],
            ["Z"]
          ])
        },
        {
          name: "Upper Chest",
          paths: bilateral([
            ["M", 118, 86],
            ["L", 86, 87],
            ["C", 84, 93, 83, 99, 82, 104],
            ["C", 93, 107, 106, 107, 118, 105],
            ["Z"]
          ])
        },
        {
          name: "Mid / Lower Chest",
          paths: bilateral([
            ["M", 118, 107],
            ["C", 106, 109, 93, 109, 82, 106],
            ["C", 81, 110, 80, 114, 80, 118],
            ["C", 84, 132, 101, 135, 118, 130],
            ["Z"]
          ])
        },
        {
          name: "Biceps",
          paths: bilateral([
            ["M", 64, 128],
            ["C", 70, 126, 75, 123, 78, 120],
            ["C", 77, 143, 74, 166, 70, 187],
            ["L", 53, 185],
            ["C", 55, 164, 59, 145, 64, 128],
            ["Z"]
          ])
        },
        {
          name: "Abs",
          paths: [
            commandsToPath([
              ["M", 98, 136],
              ["C", 106, 136, 113, 134, 120, 132],
              ["C", 127, 134, 134, 136, 142, 136],
              ["C", 142, 158, 141, 181, 138, 203],
              ["L", 136, 215],
              ["C", 132, 221, 128, 224, 125, 226],
              ["L", 115, 226],
              ["C", 112, 224, 108, 221, 104, 215],
              ["L", 102, 203],
              ["C", 99, 181, 98, 158, 98, 136],
              ["Z"]
            ], false)
          ],
          accents: [
            "M 120 135 L 120 222",
            "M 101 154 Q 120 157 139 154",
            "M 102 175 Q 120 178 138 175",
            "M 104 196 Q 120 199 136 196"
          ]
        },
        {
          name: "Obliques",
          paths: bilateral([
            ["M", 83, 132],
            ["C", 88, 135, 92, 136, 97, 136],
            ["C", 97, 158, 98, 181, 101, 203],
            ["L", 103, 215],
            ["C", 97, 211, 92, 206, 87, 200],
            ["C", 87, 178, 84, 154, 83, 132],
            ["Z"]
          ]),
          accents: [
            "M 88 156 L 95 166",
            "M 88 176 L 96 186",
            "M 152 156 L 145 166",
            "M 152 176 L 144 186"
          ]
        },
        {
          name: "Hip Abductors",
          paths: bilateral([
            ["M", 86, 202],
            ["C", 79, 217, 76, 237, 78, 258],
            ["C", 86, 246, 92, 227, 98, 211],
            ["Z"]
          ])
        },
        {
          name: "Hip Adductors",
          paths: bilateral([
            ["M", 115, 228],
            ["L", 103, 224],
            ["C", 101, 251, 103, 279, 109, 306],
            ["C", 113, 282, 115, 255, 115, 228],
            ["Z"]
          ])
        },
        {
          name: "Quads",
          paths: bilateral([
            ["M", 99, 213],
            ["L", 102, 224],
            ["C", 100, 252, 102, 281, 109, 309],
            ["L", 108, 336],
            ["L", 84, 336],
            ["C", 75, 309, 75, 282, 78, 260],
            ["C", 86, 247, 93, 229, 99, 213],
            ["Z"]
          ]),
          accents: [
            "M 93 252 Q 95 292 97 330",
            "M 147 252 Q 145 292 143 330"
          ]
        }
      ]
    },
    back: {
      label: "Back",
      silhouettes: [
        ...HEAD_SILHOUETTE,
        ...BACK_NECK_SILHOUETTE,
        ...FOREARMS_HANDS_SILHOUETTE,
        ...BACK_KNEES_FEET_SILHOUETTE
      ],
      muscles: [
        {
          name: "Rear Delts",
          paths: bilateral([
            ["M", 85, 86],
            ["L", 73, 88],
            ["C", 70, 99, 69, 111, 70, 123],
            ["C", 74, 121, 77, 119, 80, 116],
            ["C", 82, 104, 83, 94, 85, 86],
            ["Z"]
          ])
        },
        {
          name: "Side Delts",
          paths: bilateral([
            ["M", 71, 88],
            ["C", 61, 91, 56, 101, 56, 115],
            ["C", 56, 121, 59, 126, 63, 127],
            ["C", 65, 126, 67, 125, 68, 124],
            ["C", 67, 112, 68, 100, 71, 88],
            ["Z"]
          ])
        },
        {
          name: "Upper / Mid Back",
          paths: [
            symmetricCenterPath([
              [120, 70],
              [108, 70],
              [99, 79],
              [86, 86],
              [82, 116],
              [92, 134],
              [102, 150],
              [120, 156]
            ])
          ],
          accents: [
            "M 120 72 L 120 153",
            "M 96 112 L 120 132 L 144 112"
          ]
        },
        {
          name: "Lower Back",
          paths: [
            symmetricCenterPath([
              [120, 158],
              [102, 152],
              [99, 178],
              [104, 211],
              [120, 216]
            ])
          ],
          accents: [
            "M 120 160 L 120 213",
            "M 110 164 Q 108 186 111 208",
            "M 130 164 Q 132 186 129 208"
          ]
        },
        {
          name: "Lats",
          paths: bilateral([
            ["M", 81, 118],
            ["L", 91, 135],
            ["L", 101, 150],
            ["L", 98, 178],
            ["L", 103, 209],
            ["C", 97, 207, 91, 205, 87, 201],
            ["C", 82, 174, 78, 146, 81, 118],
            ["Z"]
          ])
        },
        {
          name: "Triceps",
          paths: bilateral([
            ["M", 64, 128],
            ["C", 70, 126, 75, 123, 78, 120],
            ["C", 77, 143, 74, 166, 70, 187],
            ["L", 53, 185],
            ["C", 55, 164, 59, 145, 64, 128],
            ["Z"]
          ])
        },
        {
          name: "Hip Abductors",
          paths: bilateral([
            ["M", 87, 203],
            ["C", 79, 216, 77, 232, 79, 249],
            ["C", 88, 242, 98, 229, 106, 214],
            ["Z"]
          ])
        },
        {
          name: "Glutes",
          paths: bilateral([
            ["M", 118, 217],
            ["L", 107, 215],
            ["C", 99, 230, 89, 243, 79, 251],
            ["C", 82, 266, 101, 270, 118, 262],
            ["Z"]
          ])
        },
        {
          name: "Hamstrings",
          paths: bilateral([
            ["M", 80, 256],
            ["C", 89, 269, 104, 271, 116, 265],
            ["C", 115, 289, 113, 313, 108, 335],
            ["L", 84, 335],
            ["C", 78, 311, 76, 284, 80, 256],
            ["Z"]
          ]),
          accents: [
            "M 96 272 L 96 331",
            "M 144 272 L 144 331"
          ]
        },
        {
          name: "Calves",
          paths: bilateral([
            ["M", 85, 351],
            ["L", 107, 351],
            ["C", 111, 370, 110, 392, 101, 413],
            ["L", 88, 413],
            ["C", 79, 392, 79, 370, 85, 351],
            ["Z"]
          ]),
          accents: [
            "M 96 356 L 95 392",
            "M 144 356 L 145 392"
          ]
        }
      ]
    }
  };

  function createSvgEl(tag, attrs) {
    const el = document.createElementNS(SVG_NS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => el.setAttribute(k, String(v)));
    return el;
  }

  function formatSorenessLabel(soreness) {
    if (!soreness) return "Fresh";
    return soreness.charAt(0).toUpperCase() + soreness.slice(1);
  }

  function buildMuscleAriaLabel(regionName, entry) {
    if (!entry) return regionName;
    const sorenessLabel = formatSorenessLabel(entry.recoveryStatus);
    const setsText = `${entry.sets} / ${entry.target} sets`;
    if (entry.quotaDone) {
      return `${regionName}: ${sorenessLabel}, Goal Met (${setsText})`;
    }
    if (entry.recoveryStatus === "fresh" && entry.volumeTier === "nearly_done") {
      return `${regionName}: Fresh, 70%+ goal (${setsText})`;
    }
    return `${regionName}: ${sorenessLabel} (${setsText})`;
  }

  /**
   * Renders the active ("front" or "back") SVG body diagram into containerEl.
   *
   * @param {HTMLElement} containerEl - Target container element
   * @param {"front"|"back"} viewKey - Selected body side
   * @param {Map<string, object>} evaluatedByName - Map of muscle name -> evaluated window state
   * @param {(muscleName: string) => void} onSelectMuscle - Click/keyboard callback
   */
  function renderBodyMap(containerEl, viewKey, evaluatedByName, onSelectMuscle) {
    if (!containerEl) return;
    const resolvedKey = BODY_VIEWS[viewKey] ? viewKey : "front";
    const view = BODY_VIEWS[resolvedKey];
    const hatchPatternId = `pt-quota-hatch-${resolvedKey}`;
    containerEl.innerHTML = "";

    const svg = createSvgEl("svg", {
      viewBox: VIEWBOX,
      class: "body-map-svg",
      role: "group",
      "aria-label": `${view.label} muscle readiness map`
    });

    // 0. Diagonal hatch pattern (///) overlaid on any muscle that reached 100% weekly quota.
    // Center the stroke at x = 3.25 inside [0, 6.5] so pattern tile bounds never clip half the stripe.
    const defs = createSvgEl("defs", {});
    const hatchPattern = createSvgEl("pattern", {
      id: hatchPatternId,
      width: "6.5",
      height: "6.5",
      patternUnits: "userSpaceOnUse",
      patternTransform: "rotate(45)"
    });
    hatchPattern.appendChild(createSvgEl("line", {
      x1: "3.25",
      y1: "0",
      x2: "3.25",
      y2: "6.5",
      stroke: "rgba(255, 255, 255, 0.68)",
      "stroke-width": "2.3"
    }));
    defs.appendChild(hatchPattern);
    svg.appendChild(defs);

    // 1. Neutral base anatomy silhouettes
    const baseGroup = createSvgEl("g", { class: "body-silhouette-group" });
    view.silhouettes.forEach(d => {
      baseGroup.appendChild(createSvgEl("path", { d, class: "body-silhouette-path" }));
    });
    svg.appendChild(baseGroup);

    // 2. Interactive two-axis (soreness color + quota hatch/tier) muscle regions
    const musclesLayer = createSvgEl("g", { class: "body-muscles-layer" });
    view.muscles.forEach(region => {
      const entry = evaluatedByName && evaluatedByName.get(region.name);
      const soreness = (entry && entry.recoveryStatus) ? entry.recoveryStatus : "fresh";
      const volumeTier = (entry && entry.volumeTier) ? entry.volumeTier : "priority";
      const quotaDone = Boolean(entry && entry.quotaDone);
      const ariaLabel = buildMuscleAriaLabel(region.name, entry);

      const g = createSvgEl("g", {
        class: `body-muscle-group soreness-${soreness} tier-${volumeTier}${quotaDone ? " quota-done" : ""}`,
        "data-muscle": region.name,
        "data-soreness": soreness,
        "data-volume-tier": volumeTier,
        "data-quota-done": String(quotaDone),
        role: "button",
        tabindex: "0",
        "aria-label": ariaLabel
      });

      const titleEl = createSvgEl("title", {});
      titleEl.textContent = ariaLabel;
      g.appendChild(titleEl);

      region.paths.forEach(d => {
        g.appendChild(createSvgEl("path", { d, class: "body-muscle-path" }));
      });

      if (quotaDone) {
        region.paths.forEach(d => {
          g.appendChild(createSvgEl("path", {
            d,
            class: "body-muscle-hatch",
            fill: `url(#${hatchPatternId})`
          }));
        });
      }

      if (Array.isArray(region.accents)) {
        region.accents.forEach(d => {
          g.appendChild(createSvgEl("path", { d, class: "body-muscle-accent" }));
        });
      }

      if (typeof onSelectMuscle === "function") {
        g.addEventListener("click", () => onSelectMuscle(region.name));
        g.addEventListener("keydown", evt => {
          if (evt.key === "Enter" || evt.key === " ") {
            evt.preventDefault();
            onSelectMuscle(region.name);
          }
        });
      }

      musclesLayer.appendChild(g);
    });

    svg.appendChild(musclesLayer);
    containerEl.appendChild(svg);
  }

  window.BodyMap = {
    BODY_VIEWS,
    renderBodyMap
  };
})();
