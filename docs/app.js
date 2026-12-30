"use strict";

// Grades arrive in the part of the link after #, which browsers never send to a server.
// This page keeps only what you enter in the calculator, on this device.

const POINTS = {
  "A+": 4.5, A0: 4, "B+": 3.5, B0: 3, "C+": 2.5, C0: 2, "D+": 1.5, D0: 1, F: 0,
  A: 4, B: 3, C: 2, D: 1, "F/A": 0,
};
const GRADES = ["A+", "A0", "B+", "B0", "C+", "C0", "D+", "D0", "F"];
const TABS = ["grades", "statistics", "calculator"];
const CREDITS = 3;
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const $ = (id) => document.getElementById(id);

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name in node) node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.filter((child) => child !== null && child !== ""));
  return node;
}

function svg(tag, props = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(props)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

const store = {
  get(name) {
    try {
      return JSON.parse(localStorage.getItem(`ins-${name}`));
    } catch {
      return null;
    }
  },
  set(name, value) {
    try {
      localStorage.setItem(`ins-${name}`, JSON.stringify(value));
    } catch {
      // Private windows can refuse storage. Everything still works for this visit.
    }
  },
};

const clock = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Tashkent", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const day = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Tashkent", day: "numeric", month: "short",
});
const when = (at) => `${clock.format(at * 1000)}, ${day.format(at * 1000)}`;

// Reading the link

async function unpack(text) {
  const packed = Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  const stream = new Blob([packed]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
  const data = JSON.parse(await new Response(stream).text());
  if (data.v !== 1 || !Array.isArray(data.courses) || !data.courses.length) throw new Error("Unknown data");
  return {
    term: "", official: "", ...data,
    // Credits and kind come from the transcript, so they can be missing.
    courses: data.courses.map(([number, section, title, grade, credits, kind]) => ({
      key: `${number}/${section}`, number, section, title, grade, credits, kind,
    })),
    past: (data.past ?? []).map(([name, courses]) => ({
      name, courses: courses.map(([number, title, credits, grade, kind]) => ({ number, title, credits, grade, kind })),
    })),
    history: data.history.map(([at, gpa, changes]) => ({
      at, gpa, changes: changes.map(([course, old, grade]) => ({ course, old, grade })),
    })),
  };
}

function sample() {
  const now = Math.floor(Date.now() / 1000);
  const names = [
    ["MSC1020", "001", "Linear Algebra", "A+", 3, "GE-R"], ["PHY1002", "003", "Physics 2", "A0", 3, "GE-R"],
    ["CSE2010", "002", "Discrete Mathematics", "B+", 3, "M-R"], ["GEN1031", "004", "Academic English 3", "A+", 3, "GE-R"],
    ["CSE2020", "001", "Data Structures", "", 3, "M-R"], ["ICE2004", "002", "Digital Logic Circuits", "", 3, "M-R"],
    ["CSE1015", "001", "Creative Computing", "", 2, "M-E"],
  ];
  const past = [
    ["2025 Fall", [
      ["Chemistry", 3, "B0", "GE-R"], ["Engineering Drawing", 2, "A0", "M-R"], ["Programming Basics", 3, "B+", "M-R"],
      ["World History", 2, "C+", "GE-E"], ["Statistics", 3, "B0", "GE-R"],
    ]],
    ["2026 Spring", [
      ["Philosophy", 2, "A0", "GE-E"], ["Web Design", 3, "A+", "M-E"], ["Probability", 3, "B+", "GE-R"],
      ["Computer Architecture", 3, "B0", "M-R"], ["Statics", 3, "A0", "M-R"],
    ]],
  ];
  const moment = (days, gpa, ...changes) => ({ at: now - days * 86400, gpa, changes });
  return {
    sample: true, at: now, gpa: "4.13", attempted: "12", acquired: "12", term: "2026 Fall", official: "",
    courses: names.map(([number, section, title, grade, credits, kind]) => ({
      key: `${number}/${section}`, number, section, title, grade, credits, kind,
    })),
    past: past.map(([name, courses], term) => ({
      name,
      courses: courses.map(([title, credits, grade, kind], i) => ({ number: `OLD${term + 1}0${i + 1}`, title, credits, grade, kind })),
    })),
    history: [
      moment(9.2, "4.00"),
      moment(6.4, "3.50", { course: 2, old: "", grade: "B0" }),
      moment(5.1, "3.75", { course: 2, old: "B0", grade: "B+" }),
      moment(3.3, "4.00", { course: 3, old: "", grade: "A+" }),
      moment(0.2, "4.13", { course: 0, old: "", grade: "A+" }),
    ],
  };
}

// Shared pieces

const COLOURS = {
  "A+": "a-plus", A0: "a-zero", "B+": "b-plus", B0: "b-zero", "C+": "c-plus", C0: "c-zero",
  "D+": "d-plus", D0: "d-zero", F: "f", A: "a-zero", B: "b-zero", C: "c-zero", D: "d-zero", "F/A": "f",
};

function badge(grade, extra = "") {
  const colour = grade ? (COLOURS[grade] ?? "other") : "none";
  return el("span", { className: `badge ${colour} ${grade.length > 2 ? "long" : ""} ${extra}` }, ART.badge(grade), el("b", {}, grade));
}

const tile = (kind, value, ...foot) =>
  el("div", { className: `tile ${kind}` }, el("strong", {}, value), " ", el("span", { className: "foot" }, ...foot));

function average(entries) {
  const credits = entries.reduce((sum, [, credit]) => sum + credit, 0);
  return credits ? entries.reduce((sum, [grade, credit]) => sum + POINTS[grade] * credit, 0) / credits : null;
}

const show = (value) => (value === null ? "–" : value.toFixed(2));
const credited = (amount) => `${amount} ${amount === 1 ? "credit" : "credits"}`;
const counted = (courses) =>
  courses.filter((course) => course.grade in POINTS && course.credits !== undefined).map((course) => [course.grade, course.credits]);
const everything = (data) => [...data.past.flatMap((term) => term.courses), ...data.courses];
const chevron = () => ART.icon("chevron");
// "2025 Fall" becomes "Fall 25"
const brief = (name) => name.replace(/^\d\d(\d\d) (.+)$/, "$2 $1");

function toggles(row, panel) {
  row.setAttribute("aria-expanded", "false");
  row.setAttribute("aria-controls", panel.id);
  row.onclick = () => {
    panel.hidden = !panel.hidden;
    row.setAttribute("aria-expanded", String(!panel.hidden));
  };
}

// Grades

// Grades that arrived since the last visit on this device.
function findNews(data) {
  const news = new Map();
  if (data.sample) return news;
  const seen = store.get("seen");
  for (const moment of data.history) {
    if (seen === null || moment.at <= seen) continue;
    for (const change of moment.changes) news.set(change.course, change.grade);
  }
  store.set("seen", Math.max(seen ?? 0, data.at));
  return news;
}

function showGrades(data) {
  const posted = data.courses.filter((course) => course.grade);
  const age = Date.now() / 1000 - data.at;
  const ago = age < 5400 ? "" : age < 129600 ? `${Math.round(age / 3600)} hours ago · ` : `${Math.round(age / 86400)} days ago · `;
  $("checked").replaceChildren(ART.icon("checked"), `${data.sample ? "Sample data · " : ""}Checked ${ago}${when(data.at)}`);
  $("stale").hidden = data.sample || age < 5400;

  const news = findNews(data);
  const count = (value, label) => tile("second count", value, label);
  let second = count(`${posted.length} of ${data.courses.length}`, "posted");
  if (news.size) {
    const back = count([...news.values()].slice(0, 2).join(" "), `${news.size} new`);
    second = el("button", { type: "button", className: "flip", ariaLabel: `${posted.length} of ${data.courses.length} posted, ${news.size} new` }, second, back);
    const turn = () => second.classList.toggle("turned");
    second.onclick = turn;
    setTimeout(turn, 700);
    setTimeout(() => second.classList.remove("turned"), 4200);
  }
  $("tiles").replaceChildren(
    data.past.length
      ? tile("first", data.gpa || "–", el("span", {}, "this term"), el("span", {}, `overall ${show(average(counted(everything(data))))}`))
      : tile("first", data.gpa || "–", el("span", {}, "GPA"), el("span", {}, data.acquired ? `${data.acquired} credits` : "")),
    second,
  );

  const listed = data.courses
    .map((course, i) => ({ course, fresh: news.has(i) }))
    .sort((one, two) => Boolean(two.course.grade) - Boolean(one.course.grade));
  const colours = listed.map(({ course }) => (course.grade ? (COLOURS[course.grade] ?? "other") : ""));
  $("sky").replaceChildren(ART.sky(colours, listed.map(({ course }) => POINTS[course.grade])));
  $("courses").replaceChildren(
    ...listed.map(({ course, fresh }) =>
      el("li", { className: "row" },
        badge(course.grade),
        el("div", { className: "title" }, course.title,
          el("small", {}, `${course.number} · ${course.section}${course.grade ? "" : " · waiting"}`)),
        fresh ? el("span", { className: "new" }, "new") : null)),
  );
}

// Statistics

function showOverall(data) {
  const terms = data.past.map((term) => ({ ...term, gpa: average(counted(term.courses)) }));
  const has = terms.length > 0;
  for (const id of ["overall", "past"]) $(id).hidden = !has;
  if (!has) return;

  const all = counted(everything(data));
  const best = terms.filter((term) => term.gpa !== null).sort((one, two) => two.gpa - one.gpa)[0];
  $("overall").replaceChildren(
    tile("first", show(average(all)), el("span", {}, "overall"), el("span", {}, credited(all.reduce((sum, [, credit]) => sum + credit, 0)))),
    best ? tile("second", show(best.gpa), el("span", {}, "best, ", el("span", { className: "whole" }, brief(best.name)))) : "",
  );
  $("official").hidden = !data.official;
  $("official").textContent = `INS shows ${data.official} for finished terms. It may count retaken or special courses differently.`;

  const points = terms.filter((term) => term.gpa !== null).map((term) => ({ gpa: term.gpa, tick: brief(term.name), text: `${term.name} · ${credited(counted(term.courses).reduce((sum, [, credit]) => sum + credit, 0))}` }));
  const now = Number.parseFloat(data.gpa);
  const posted = data.courses.filter((course) => course.grade).length;
  if (posted && Number.isFinite(now)) {
    const partly = posted < data.courses.length;
    points.push({ gpa: now, tick: data.term ? brief(data.term) : "now", text: `${data.term || "This term"} · ${partly ? `${posted} of ${data.courses.length} posted` : "all posted"}` });
  }
  $("by-term").hidden = points.length < 2;
  if (points.length > 1) chart($("terms-chart"), points, { name: "GPA by term" });

  $("terms").replaceChildren(
    ...terms.flatMap((term, i) => {
      const list = el("ul", { className: "courses inside", id: `term-${i}`, hidden: true },
        ...term.courses.map((course) =>
          el("li", { className: "row" }, badge(course.grade, "small"),
            el("div", { className: "title" }, course.title, el("small", {}, `${course.number} · ${credited(course.credits)}`)))));
      const row = el("button", { type: "button", className: "bar term" },
        el("span", { className: "title" }, term.name), el("span", { className: "count" }, show(term.gpa)), chevron());
      toggles(row, list);
      return [[row, list]];
    }).reverse().flat(),
  );
}

function showBreakdown(data) {
  const major = (course) => course.kind?.startsWith("M-");
  const general = (course) => course.kind?.startsWith("GE-");
  const filters = { "All terms": () => true, "This term": (course) => data.courses.includes(course), Major: major, General: general };
  const pick = (name) => {
    for (const button of $("filters").children) button.setAttribute("aria-pressed", String(button.textContent === name));
    drawBreakdown(everything(data).filter(filters[name]));
  };
  $("filters").hidden = !data.past.length;
  $("filters").replaceChildren(
    ...Object.keys(filters).map((name) => el("button", { type: "button", onclick: () => pick(name) }, name)),
  );
  pick("All terms");
}

function drawBreakdown(courses) {
  const groups = new Map();
  for (const course of courses) groups.set(course.grade, [...(groups.get(course.grade) ?? []), course.title]);
  const waiting = groups.get("") ?? [];
  groups.delete("");
  // Show gaps between the best and lowest grade. Results outside the scale follow.
  const places = [...groups.keys()].map((grade) => GRADES.indexOf(grade)).filter((place) => place >= 0);
  const scale = places.length ? GRADES.slice(Math.min(...places), Math.max(...places) + 1) : [];
  const others = [...groups.keys()].filter((grade) => !GRADES.includes(grade)).sort();
  const rows = [...scale, ...others].map((grade) => [grade, groups.get(grade) ?? []]);
  if (waiting.length) rows.push(["", waiting]);

  $("breakdown").replaceChildren(
    places.length || others.length ? "" : el("p", { className: "empty" }, "No grades posted yet. Each one adds a square here."),
    ...rows.flatMap(([grade, titles], i) => {
      const units = titles.map(() => el("i", { className: grade ? (COLOURS[grade] ?? "other") : "none" }, ART.unit(grade)));
      const names = el("p", { className: "names", id: `names-${i}`, hidden: true }, titles.join(", "));
      const label = `${grade || "Waiting"}: ${titles.length} ${titles.length === 1 ? "course" : "courses"}`;
      const row = el("button", { type: "button", className: `bar ${grade ? "" : "wait"}`, disabled: !titles.length, ariaLabel: label },
        el("b", {}, grade || "waiting"),
        el("span", { className: "units" }, ...units),
        el("span", { className: "count" }, String(titles.length)),
        titles.length ? chevron() : el("span"));
      if (titles.length) toggles(row, names);
      return [row, names];
    }),
  );
}

const story = (data, moment, first) =>
  moment.changes.map((change) => `${change.grade} ${data.courses[change.course].title}`).join(", ") ||
  (first ? "recording started" : "GPA changed");

function showTrend(data) {
  const points = data.history
    .map((moment, i) => ({ gpa: Number.parseFloat(moment.gpa), tick: day.format(moment.at * 1000), text: `${when(moment.at)} · ${story(data, moment, i === 0)}` }))
    .filter((point) => Number.isFinite(point.gpa));
  if (points.length < 2) {
    const since = data.history.length ? ` Recording started ${day.format(data.history[0].at * 1000)}.` : "";
    $("trend").replaceChildren(el("p", { className: "empty" }, `The line starts with your next GPA change.${since}`));
    return;
  }
  chart($("trend"), points, { name: "This term’s GPA over time", stepped: true });
}

// A line of GPA values. Move a finger, pointer or the arrow keys to read each one.
function chart(box, points, { name, stepped = false }) {
  const readout = el("p", { className: "readout" });
  const plot = el("div", { className: "plot", tabIndex: 0, role: "slider", ariaLabel: name, ariaValueMin: "0", ariaValueMax: String(points.length - 1) });
  box.replaceChildren(readout, plot);
  let chosen = points.length - 1;
  let choose = () => {};

  const draw = () => {
    const width = plot.clientWidth;
    if (!width) return;
    const [height, left, right, top, bottom] = [190, 34, 8, 10, 26];
    const values = points.map((point) => point.gpa);
    const span = Math.max(...values) - Math.min(...values);
    const step = [0.05, 0.1, 0.25, 0.5, 1].find((size) => (span + size) / size <= 5) ?? 1;
    const low = Math.max(0, Math.floor(Math.min(...values) / step - 0.01) * step);
    const high = Math.max(low + step, Math.ceil(Math.max(...values) / step - 0.001) * step);
    const x = (i) => left + 8 + (i * (width - left - right - 16)) / (points.length - 1);
    const y = (gpa) => top + ((high - gpa) * (height - top - bottom)) / (high - low);
    const drawing = svg("svg", { height, viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
    for (let value = low; value <= high + 0.001; value += step) {
      const label = svg("text", { x: 0, y: y(value) + 4 }, value.toFixed(step < 0.5 ? 2 : 1));
      drawing.append(svg("line", { class: "grid", x1: left, x2: width - right, y1: y(value), y2: y(value) }), label);
    }
    // Within a term the GPA holds until the next update, so that line moves in steps.
    const path = points.map((point, i) => `${i ? (stepped ? `H${x(i)}V` : `L${x(i)} `) : `M${x(0)} `}${y(point.gpa)}`).join("");
    const cross = svg("line", { class: "cross", y1: top, y2: height - bottom });
    const dots = points.map((point, i) => {
      const last = i === points.length - 1;
      return svg("g", { class: last ? "dot last" : "dot" }, ...ART.marker(Math.round(x(i)), Math.round(y(point.gpa)), last));
    });
    // Name every point when there is room, otherwise only the first and last.
    const roomy = !stepped && x(1) - x(0) >= 56;
    const ends = points.at(-1).tick === points[0].tick ? [0] : [0, points.length - 1];
    const ticks = (roomy ? points.map((_, i) => i) : ends).map((i) =>
      svg("text", { x: roomy ? x(i) : i ? width - right : left, y: height - 4, "text-anchor": roomy ? "middle" : i ? "end" : "start" }, points[i].tick));
    drawing.append(cross, svg("path", { class: "path", d: path }), ...dots, ...ticks);
    plot.replaceChildren(drawing);

    choose = (i) => {
      chosen = Math.min(points.length - 1, Math.max(0, i));
      const point = points[chosen];
      cross.setAttribute("x1", x(chosen));
      cross.setAttribute("x2", x(chosen));
      dots.forEach((dot, place) => dot.classList.toggle("on", place === chosen));
      readout.replaceChildren(el("strong", {}, point.gpa.toFixed(2)), el("span", {}, point.text));
      plot.setAttribute("aria-valuenow", chosen);
      plot.setAttribute("aria-valuetext", `${point.gpa.toFixed(2)}, ${point.text}`);
    };
    choose(chosen);
    const point = (event) => {
      const place = event.clientX - plot.getBoundingClientRect().left;
      choose(Math.round(((place - x(0)) / (x(points.length - 1) - x(0))) * (points.length - 1)));
    };
    plot.onpointermove = point;
    plot.onpointerdown = point;
  };
  plot.onkeydown = (event) => {
    const move = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, Home: -points.length, End: points.length }[event.key];
    if (!move) return;
    event.preventDefault();
    choose(chosen + move);
  };
  new ResizeObserver(draw).observe(plot);
}

function showTimeline(data) {
  const items = data.history.map((moment, i) => {
    const before = i ? data.history[i - 1].gpa : "";
    const gpa = !moment.gpa ? "" : before && before !== moment.gpa ? `GPA ${before} → ${moment.gpa}` : `GPA ${moment.gpa}`;
    const start = i ? "" : "Recording started";
    return el("li", {},
      el("time", { dateTime: new Date(moment.at * 1000).toISOString() }, when(moment.at)),
      ...moment.changes.map((change) =>
        el("div", { className: "row" }, badge(change.grade, "small"),
          el("div", { className: "title" }, data.courses[change.course].title,
            change.old ? el("small", {}, `changed from ${change.old}`) : null))),
      el("p", {}, [start, gpa].filter(Boolean).join(" · ")));
  });
  $("timeline").replaceChildren(...(items.length ? items.reverse() : [el("li", { className: "empty" }, "Nothing recorded yet.")]));
}

// Calculator

function showCalculator(data) {
  const saved = (!data.sample && store.get("calculator")) || {};
  const credits = { ...saved.credits };
  const expected = { ...saved.expected };
  const posted = data.courses.filter((course) => course.grade);
  const waiting = data.courses.filter((course) => !course.grade);
  // The transcript's credits win. Ask only for the ones INS did not give us.
  const credit = (course) => course.credits ?? credits[course.key] ?? CREDITS;
  const past = data.past.flatMap((term) => counted(term.courses));
  const known = () => posted.filter((course) => course.grade in POINTS).map((course) => [course.grade, credit(course)]);
  const check = el("p", { className: "hint" });

  const update = () => {
    if (!data.sample) store.set("calculator", { credits, expected });
    const picks = waiting.filter((course) => expected[course.key]);
    const hoped = [...known(), ...picks.map((course) => [expected[course.key], credit(course)])];
    const top = [...known(), ...waiting.map((course) => ["A+", credit(course)])];
    const now = Number.parseFloat(data.gpa);
    const left = waiting.length - picks.length;
    $("results").replaceChildren(
      el("div", { className: "tiles" },
        picks.length
          ? tile("first", show(average(hoped)), el("span", {}, "estimated"), el("span", {}, left ? `${left} still open` : Number.isFinite(now) ? `now ${data.gpa}` : ""))
          : tile("first", data.gpa || "–", el("span", {}, "GPA now")),
        waiting.length ? tile("second", show(average(top)), "with all A+") : null),
      past.length
        ? el("p", { className: "strip" },
          el("span", {}, "overall ", el("strong", {}, show(average([...past, ...known()]))),
            ...(picks.length ? [" → ", el("strong", {}, show(average([...past, ...hoped])))] : [])),
          waiting.length ? el("span", {}, "with all A+ ", el("strong", {}, show(average([...past, ...top])))) : null)
        : "",
    );

    // INS counts credits only for posted courses, so they reveal wrong entries.
    const total = posted.reduce((sum, course) => sum + credit(course), 0);
    const mine = average(known());
    const attempted = Number.parseFloat(data.attempted);
    let text = "";
    if (posted.length && attempted && total !== attempted) {
      text = `INS counts ${attempted} credits for these courses. Yours add up to ${total}, so adjust them first.`;
    } else if (mine !== null && Number.isFinite(now) && Math.abs(mine - now) > 0.011) {
      text = `The total is right, but these credits give ${mine.toFixed(2)} and INS shows ${data.gpa}. Check which course has which credits.`;
    }
    check.classList.toggle("off", Boolean(text));
    check.textContent = text || "These credits match your INS total and GPA.";
    check.hidden = !posted.length || (!text && !attempted);
  };

  const stepper = (course) => {
    if (course.credits !== undefined) return el("span", { className: "credits" }, credited(course.credits));
    const value = el("output", {});
    const less = el("button", { type: "button", ariaLabel: `Fewer credits for ${course.title}` }, ART.icon("minus"));
    const more = el("button", { type: "button", ariaLabel: `More credits for ${course.title}` }, ART.icon("plus"));
    const show = () => {
      const amount = credit(course);
      value.textContent = credited(amount);
      less.disabled = amount <= 0;
      more.disabled = amount >= 9;
    };
    const change = (by) => () => {
      credits[course.key] = credit(course) + by;
      show();
      update();
    };
    less.onclick = change(-1);
    more.onclick = change(1);
    show();
    return el("div", { className: "credits" }, less, value, more);
  };

  const entry = (course) => {
    const name = el("div", { className: "title" }, course.title);
    if (course.grade) {
      const points = course.grade in POINTS ? "" : ", not counted in GPA";
      return el("div", { className: "entry" }, name, el("span", { className: "pick" }, badge(course.grade, "small"), `posted${points}`), stepper(course));
    }
    const select = el("select", { ariaLabel: `Expected grade for ${course.title}` },
      el("option", { value: "" }, "Pick"), ...GRADES.map((grade) => el("option", { value: grade }, grade)));
    select.value = expected[course.key] ?? "";
    const mark = () => (select.className = COLOURS[select.value] ?? "");
    select.onchange = () => {
      if (select.value) expected[course.key] = select.value;
      else delete expected[course.key];
      mark();
      update();
    };
    mark();
    return el("div", { className: "entry" }, name, el("div", { className: "pick" }, select), stepper(course));
  };

  $("waiting").replaceChildren(
    ...(waiting.length
      ? [el("h2", {}, "Expected grades"), ...waiting.map(entry)]
      : [el("p", { className: "empty" }, "Every grade is posted, so there is nothing left to estimate.")]),
  );
  const unsure = posted.some((course) => course.credits === undefined);
  $("posted").replaceChildren(...(unsure ? [el("h2", {}, "Posted courses"), check, ...posted.map(entry)] : []));
  update();
}

// Navigation

function open(name, from) {
  for (const tab of TABS) {
    const chosen = tab === name;
    $(tab).hidden = !chosen;
    $(`tab-${tab}`).setAttribute("aria-selected", String(chosen));
    $(`tab-${tab}`).tabIndex = chosen ? 0 : -1;
  }
  if (!from || from === name) return;
  scrollTo(0, 0);
  if (calm.matches) return;
  // The heading travels further than the content, like turning to the next pane.
  const side = Math.sign(TABS.indexOf(name) - TABS.indexOf(from));
  const glide = (node, distance) =>
    node.animate([{ translate: `${side * distance}px` }, { translate: "0" }], { duration: 260, easing: "cubic-bezier(0.1, 0.9, 0.2, 1)" });
  for (const node of $(name).children) glide(node, node.tagName === "H1" ? 140 : 40);
}

function start(data) {
  $("start").hidden = true;
  $("app").hidden = false;
  $("tabs").hidden = false;
  for (const tab of TABS) $(`tab-${tab}`).firstElementChild.replaceChildren(ART.icon(tab));
  showGrades(data);
  showOverall(data);
  showBreakdown(data);
  showTrend(data);
  showTimeline(data);
  showCalculator(data);
  let current = TABS[0];
  const go = (name) => {
    if (name !== current) window.Telegram?.WebApp?.HapticFeedback?.selectionChanged();
    open(name, current);
    current = name;
  };
  for (const tab of TABS) $(`tab-${tab}`).onclick = () => go(tab);
  $("tabs").onkeydown = (event) => {
    const move = { ArrowLeft: 2, ArrowRight: 1 }[event.key];
    if (!move) return;
    go(TABS[(TABS.indexOf(current) + move) % 3]);
    $(`tab-${current}`).focus();
  };
  open(current);
}

function welcome(text) {
  $("start-logo").replaceChildren(ART.logo());
  $("start-text").textContent = text;
  $("start").hidden = false;
  $("sample").onclick = () => start(sample());
}

function meetTelegram() {
  const app = window.Telegram?.WebApp;
  if (!app) return;
  app.ready();
  app.expand();
  if (!app.isVersionAtLeast("6.1")) return;
  app.setHeaderColor(app.isVersionAtLeast("6.9") ? "#0b1230" : "bg_color");
  app.setBackgroundColor("#0b1230");
  if (app.isVersionAtLeast("7.10")) app.setBottomBarColor("#111a42");
}

async function main() {
  if (window.Telegram) meetTelegram();
  else $("telegram").addEventListener("load", meetTelegram);
  // Telegram adds its own details behind ours, after ? or &.
  const packed = location.hash.slice(1).split(/[?&]/)[0];
  if (!packed || packed.startsWith("tgWebApp")) {
    welcome("Your grades, statistics and a GPA calculator. Open this page with the Grades button in your bot’s chat.");
  } else if (!("DecompressionStream" in window)) {
    welcome("This phone’s browser is too old for the app. Update it, or send /grades to your bot.");
  } else {
    try {
      start(await unpack(packed));
    } catch {
      welcome("This link is damaged. Open the app again with the Grades button in your bot’s chat.");
    }
  }
}

main();
