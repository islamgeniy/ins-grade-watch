"use strict";

// Everything drawn in the app: logo, icons, grade badges and the constellation.
// Colours live in style.css. Nothing here ever contains a student's text.

const ART = (() => {
  const draw = (width, height, shapes) => {
    const text = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" fill="none" aria-hidden="true">${shapes}</svg>`;
    return document.importNode(new DOMParser().parseFromString(text, "image/svg+xml").documentElement, true);
  };
  const marks = (shapes) => [...draw(1, 1, shapes).childNodes];
  const round = (value) => Math.round(value * 100) / 100;

  // A four-pointed star.
  const star = (x, y, size) =>
    `M${x} ${y - size}Q${x} ${y} ${x + size} ${y}Q${x} ${y} ${x} ${y + size}Q${x} ${y} ${x - size} ${y}Q${x} ${y} ${x} ${y - size}Z`;

  // Icons use the text colour and an accent.
  const ACCENT = "var(--icon-accent)";
  const icons = (shapes) => (name) => draw(24, 24, shapes[name]);
  const dots = (points, radius, fill) => points.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="${radius}" fill="${fill}"/>`).join("");
  const fine = 'stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"';
  const SKY = [[196, 196], [232, 128], [284, 150], [332, 84], [352, 196], [300, 226], [246, 238], [366, 130], [214, 84], [270, 96], [330, 162], [180, 236]];
  return {
    logo: () =>
      draw(120, 120, `<rect width="120" height="120" rx="28" fill="#1a2659"/><circle cx="58" cy="66" r="47" stroke="#46549a"/><circle cx="58" cy="66" r="30" stroke="#46549a"/><path d="M24 96 54 30l30 66M37 68h34" stroke="#f2f0ea" stroke-width="4.5" stroke-linecap="round"/>${dots([[24, 96], [84, 96]], 6, "#f2f0ea")}${dots([[37, 68], [71, 68]], 4.5, "#f2f0ea")}<circle cx="54" cy="30" r="7" fill="#f2f0ea"/><path d="${star(92, 34, 22)}" fill="#ffb454"/>`),
    icon: icons({
      grades: `<path d="M10.5 6H20M10.5 12H20M10.5 18H17" ${fine}/><path d="${star(5, 6, 3.6)}" fill="${ACCENT}"/><circle cx="5" cy="12" r="1.7" fill="currentColor"/><circle cx="5" cy="18" r="1.8" ${fine}/>`,
      statistics: `<path d="m4 18 5-7 5 3 5.5-8.5" ${fine}/>${dots([[4, 18], [9, 11], [14, 14]], 1.8, "currentColor")}<path d="${star(19.5, 5.5, 4)}" fill="${ACCENT}"/>`,
      calculator: `<rect x="5" y="3" width="14" height="18" rx="1.5" ${fine}/><path d="M8.5 7.5h7" ${fine}/>${dots([[8.5, 12], [12, 12], [15.5, 12], [8.5, 16.5], [12, 16.5]], 1.1, "currentColor")}<path d="${star(15.5, 16.5, 2.4)}" fill="${ACCENT}"/>`,
      checked: `<circle cx="12" cy="12" r="8.5" ${fine}/><path d="m8.5 12.2 2.5 2.5 4.5-5" stroke="${ACCENT}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>`,
      chevron: `<path d="m6 9.5 6 6 6-6" ${fine}/>`,
      plus: `<path d="M12 5v14M5 12h14" ${fine}/>`,
      minus: `<path d="M5 12h14" ${fine}/>`,
    }),
    badge: (grade) =>
      grade
        ? draw(48, 48, '<circle cx="24" cy="24" r="17.5" fill="var(--grade)"/><circle cx="24" cy="24" r="21" stroke="var(--grade)"/><path d="M24 0v4M24 44v4M0 24h4M44 24h4" stroke="var(--grade)" stroke-width="1.4"/>')
        : draw(48, 48, '<circle cx="24" cy="24" r="17" stroke="var(--faint)" stroke-width="1.4" stroke-dasharray="2 4" stroke-linecap="round"/>'),
    unit: (grade) =>
      grade
        ? draw(20, 20, `<path d="${star(10, 10, 10)}" fill="var(--grade)"/><circle cx="10" cy="10" r="4.6" fill="var(--grade)"/>`)
        : draw(20, 20, '<circle cx="10" cy="10" r="5.5" stroke="var(--faint)" stroke-width="1.4"/>'),
    marker: (x, y, last) =>
      marks(last ? `<path d="${star(x, y, 16)}" class="mark"/>` : `<circle cx="${x}" cy="${y}" r="5" class="mark" stroke="var(--ground)" stroke-width="2"/>`),
    // The term as a constellation. Better grades are bigger stars, waiting courses are faint rings.
    sky: (courses, weights) => {
      const places = SKY.slice(0, courses.length);
      const lit = courses.filter(Boolean).length;
      const line = (points) => (points.length > 1 ? `M${points.map((point) => point.join(" ")).join("L")}` : "");
      let shapes = [60, 110, 160, 210, 260, 310].map((radius) => `<circle cx="250" cy="262" r="${radius}" stroke="var(--rule)"/>`).join("");
      for (let turn = 30; turn < 180; turn += 30) {
        const angle = (turn * Math.PI) / 180;
        shapes += `<path d="M250 262 ${round(250 + 330 * Math.cos(angle))} ${round(262 - 330 * Math.sin(angle))}" stroke="var(--rule)"/>`;
      }
      shapes += `<path d="${line(places.slice(Math.max(0, lit - 1)))}" stroke="var(--faint)" stroke-dasharray="2 5" stroke-linecap="round"/><path d="${line(places.slice(0, lit))}" stroke="currentColor" stroke-width="1.2"/>`;
      places.forEach(([x, y], i) => {
        const size = 3.5 + 0.8 * (weights[i] ?? 2);
        shapes += courses[i]
          ? `<path d="${star(x, y, round(size * 3.2))}" fill="var(--${courses[i]})"/><circle cx="${x}" cy="${y}" r="${round(size)}" fill="#fff"/>`
          : `<circle cx="${x}" cy="${y}" r="5" fill="var(--ground)" stroke="var(--faint)" stroke-width="1.2"/>`;
      });
      return draw(390, 262, shapes);
    },
  };
})();
