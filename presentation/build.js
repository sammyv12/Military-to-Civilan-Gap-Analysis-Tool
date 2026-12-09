const pptxgen = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const { applyTheme } = require("/root/.claude/skills/synced/a61909df-5b03-4e44-a8cd-6c8efad11571_4612fea4-ad80-42ed-9165-892b554d97ab/pptx/scripts/apply_theme.js");

// VA Design System tokens (design.va.gov/foundation/color-palette)
const HEX = {
  navy: "162E51", blueDark: "1A4480", blue: "005EA2", gold: "FFBE2E", red: "D83933",
  green: "008817", gray: "F0F0F0", grayMid: "DFE1E2", grayText: "565C65", ink: "1B1B1B", white: "FFFFFF",
};
const THEME = {
  name: "VA Career Match",
  headFontFace: "Arial",
  bodyFontFace: "Arial",
  colors: {
    dk1: HEX.ink, lt1: HEX.white, dk2: HEX.navy, lt2: HEX.gray,
    accent1: HEX.blue, accent2: HEX.gold, accent3: HEX.blueDark, accent4: HEX.red,
    accent5: HEX.green, accent6: "A9AEB1", hlink: HEX.blue, folHlink: HEX.blueDark,
  },
};

async function icon(name, color, size = 256) {
  const svg = RDS.renderToStaticMarkup(React.createElement(fa[name], { color: "#" + color, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";
  pres.title = "Military Career Match: Gap Analysis";
  pres.author = "Samuel Smith";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  pres.defineSlideMaster({
    title: "Dark title",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.7, w: 8.8, h: 1.2, fontSize: 40, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 3.0, w: 8.8, h: 0.8, fontSize: 20, color: C.accent2, valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "Title only",
    background: { color: C.background1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9, h: 0.75, fontSize: 30, bold: true, color: C.text2, valign: "middle", margin: 0 }, text: "" } },
      { text: { text: "Military Career Match  ·  Gap Analysis", options: { x: 0.5, y: 5.2, w: 5, h: 0.3, fontSize: 10, color: HEX.grayText, margin: 0 } } },
    ],
    slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: HEX.grayText, align: "right" },
  });

  const T = (s, t) => s.addText(t, { placeholder: "title" });
  const circle = (s, x, y, d, fill, name) => s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: name });
  const txt = (s, t, o) => s.addText(t, { isTextBox: true, margin: 0, ...o });
  const frame = (s, x, y, w, h, label, iconData, name) => {
    s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: C.background2 }, line: { color: C.accent1, width: 2, dashType: "dash" }, objectName: name });
    const d = Math.min(0.8, h * 0.35);
    s.addImage({ data: iconData, x: x + w / 2 - d / 2, y: y + h / 2 - d * 0.9, w: d, h: d, altText: label });
    txt(s, label, { x: x + 0.15, y: y + h / 2 + d * 0.25, w: w - 0.3, h: 0.5, fontSize: h > 2 ? 18 : 14, bold: true, color: C.accent1, align: "center", valign: "top" });
  };

  const I = {
    medal: await icon("FaMedal", HEX.navy), brief: await icon("FaBriefcase", HEX.navy), arrowGold: await icon("FaArrowRight", HEX.gold),
    shieldW: await icon("FaUserShield", HEX.white), qW: await icon("FaQuestion", HEX.white), briefW: await icon("FaBriefcase", HEX.white),
    arrowBlue: await icon("FaArrowRight", HEX.blue), listB: await icon("FaListUl", HEX.white), searchB: await icon("FaSearch", HEX.white), routeB: await icon("FaRoute", HEX.white),
    check: await icon("FaCheck", HEX.white), times: await icon("FaTimes", HEX.white), minus: await icon("FaMinus", HEX.navy),
    userCheck: await icon("FaUserCheck", HEX.white), chart: await icon("FaChartBar", HEX.white), puzzle: await icon("FaPuzzlePiece", HEX.white), grad: await icon("FaGraduationCap", HEX.white),
    db: await icon("FaDatabase", HEX.blue), laptop: await icon("FaLaptopCode", HEX.white), medic: await icon("FaUserMd", HEX.white), wrench: await icon("FaWrench", HEX.white),
    video: await icon("FaVideo", HEX.blue), image: await icon("FaImage", HEX.blue), flask: await icon("FaFlask", HEX.white), clip: await icon("FaClipboardCheck", HEX.white),
    warn: await icon("FaExclamationTriangle", HEX.red), comments: await icon("FaComments", HEX.navy), userShieldN: await icon("FaUserShield", HEX.navy),
  };

  // 1. Title
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "Dark title", sectionTitle: "Introduction" });
  circle(s, 0.6, 0.55, 0.85, C.accent2, "Medal circle");
  s.addImage({ data: I.medal, x: 0.8, y: 0.75, w: 0.45, h: 0.45, altText: "Military medal" });
  s.addImage({ data: I.arrowGold, x: 1.65, y: 0.8, w: 0.4, h: 0.35, altText: "to" });
  circle(s, 2.25, 0.55, 0.85, C.background1, "Briefcase circle");
  s.addImage({ data: I.brief, x: 2.45, y: 0.75, w: 0.45, h: 0.45, altText: "Civilian career" });
  s.addText("Military Career Match", { placeholder: "title" });
  s.addText("Finding the gap between military experience and a civilian career", { placeholder: "body" });
  txt(s, "Samuel Smith  ·  [Course name]  ·  [School]  ·  December 2026", { x: 0.6, y: 4.5, w: 8.8, h: 0.4, fontSize: 16, color: C.background1, objectName: "Presenter line" });
  s.addNotes("~20 s. Hi, I'm Samuel. My capstone is Military Career Match: a tool that takes what a service member actually did in the military and shows which civilian careers fit, and exactly what's missing to get there.");

  // 2. Motivation
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Introduction" });
  T(s, "The challenge: skills lost in translation");
  const flow = [
    { x: 1.0, fill: C.text2, img: I.shieldW, label: "25B · 68W · 91B", sub: "a job code" },
    { x: 4.3, fill: C.accent4, img: I.qW, label: "Which careers?", sub: "what's missing?" },
    { x: 7.6, fill: C.accent1, img: I.briefW, label: "Civilian job", sub: "a career" },
  ];
  flow.forEach((f, i) => {
    circle(s, f.x, 1.3, 1.4, f.fill, "Flow circle " + (i + 1));
    s.addImage({ data: f.img, x: f.x + 0.4, y: 1.7, w: 0.6, h: 0.6, altText: f.label });
    txt(s, f.label, { x: f.x - 0.6, y: 2.8, w: 2.6, h: 0.4, fontSize: 20, bold: true, color: C.text2, align: "center" });
    txt(s, f.sub, { x: f.x - 0.6, y: 3.2, w: 2.6, h: 0.35, fontSize: 14, color: HEX.grayText, align: "center" });
    if (i < 2) s.addImage({ data: I.arrowBlue, x: f.x + 1.85, y: 1.75, w: 0.6, h: 0.5, altText: "arrow" });
  });
  const pains = [
    { img: I.listB, t: "Job codes hide real skills" },
    { img: I.searchB, t: "Hard to see which careers fit" },
    { img: I.routeB, t: "No clear plan to close gaps" },
  ];
  pains.forEach((p, i) => {
    const x = 0.5 + i * 3.1;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 3.85, w: 2.8, h: 1.0, rectRadius: 0.1, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: "Pain card " + (i + 1) });
    circle(s, x + 0.2, 4.1, 0.5, C.text2, "Pain icon " + (i + 1));
    s.addImage({ data: p.img, x: x + 0.32, y: 4.22, w: 0.26, h: 0.26, altText: p.t });
    txt(s, p.t, { x: x + 0.85, y: 3.95, w: 1.85, h: 0.8, fontSize: 16, bold: true, color: C.text2, valign: "middle" });
  });
  s.addNotes("~40 s. Every year service members leave with years of real experience, but it's written as job codes like 25B or 68W. Civilian employers and the veterans themselves struggle to translate that into careers. Three problems: the code hides the skills, it's hard to see which careers really fit, and there's no concrete plan for what to learn next. [Optional: add one sourced statistic here, e.g. veteran underemployment, with its citation.]");

  // 3. Positioning
  pres.addSection({ title: "Positioning" });
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Positioning" });
  T(s, "Positioning: what exists vs. what this adds");
  const cols = ["Uses your confirmed skills", "Shows the gap", "Plan to close it"];
  const rows = [
    { name: "Code crosswalks", sub: "O*NET, CareerOneStop: MOS → job list", m: ["x", "x", "~"] },
    { name: "Keyword job matching", sub: "résumé text vs. posting text", m: ["~", "~", "x"] },
    { name: "Military Career Match", sub: "this project", m: ["y", "y", "y"], hi: true },
  ];
  cols.forEach((c, j) => txt(s, c, { x: 4.4 + j * 1.75, y: 1.2, w: 1.6, h: 0.65, fontSize: 14, bold: true, color: C.text2, align: "center", valign: "bottom" }));
  rows.forEach((r, i) => {
    const y = 2.0 + i * 0.95;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y, w: 9, h: 0.8, rectRadius: 0.08, fill: { color: r.hi ? C.text2 : C.background2 }, line: { color: r.hi ? C.text2 : C.background2 }, objectName: "Row " + (i + 1) });
    txt(s, [{ text: r.name, options: { fontSize: 18, bold: true, breakLine: true } }, { text: r.sub, options: { fontSize: 12 } }],
      { x: 0.7, y, w: 3.6, h: 0.8, color: r.hi ? C.background1 : C.text2, valign: "middle" });
    r.m.forEach((m, j) => {
      const cx = 4.4 + j * 1.75 + 0.8 - 0.25;
      const fill = m === "y" ? C.accent5 : m === "x" ? C.accent4 : C.accent2;
      circle(s, cx, y + 0.15, 0.5, fill, `Mark ${i + 1}-${j + 1}`);
      s.addImage({ data: m === "y" ? I.check : m === "x" ? I.times : I.minus, x: cx + 0.13, y: y + 0.28, w: 0.24, h: 0.24, altText: m === "y" ? "yes" : m === "x" ? "no" : "partly" });
    });
  });
  txt(s, "Builds on: O*NET Related Occupations model (HumRRO 2012) · OPM job-analysis guidance", { x: 0.5, y: 4.85, w: 9, h: 0.3, fontSize: 12, italic: true, color: HEX.grayText });
  s.addNotes("~35 s. Existing tools fall in two camps. Crosswalks like O*NET and CareerOneStop map a job code to a list of civilian jobs, which is useful, but they treat everyone with the same code the same and don't show a personal gap. Keyword matchers compare résumé text to postings, which is noisy. My tool scores the skills the person actually confirms, shows the specific gap for each career, and points to programs to close it. The model's structure follows the O*NET related-occupations research and OPM guidance on job analysis. [Check the yes/partly/no marks match your own literature review.]");

  // 4. Approach pipeline
  pres.addSection({ title: "Approach" });
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Approach" });
  T(s, "Approach: from military job to a gap plan");
  const steps = [
    { img: I.shieldW, t: "Enter job", d: "title, MOS, rank" },
    { img: I.userCheck, t: "Confirm skills", d: "suggested, never auto-added" },
    { img: I.chart, t: "Score careers", d: "all 1,016 occupations" },
    { img: I.puzzle, t: "Find gaps", d: "missing or below level" },
    { img: I.grad, t: "Close gaps", d: "programs near your ZIP" },
  ];
  steps.forEach((st, i) => {
    const x = 0.55 + i * 1.85;
    circle(s, x + 0.3, 1.3, 1.1, i === 3 ? C.accent4 : C.accent1, "Step " + (i + 1));
    s.addImage({ data: st.img, x: x + 0.6, y: 1.6, w: 0.5, h: 0.5, altText: st.t });
    txt(s, st.t, { x, y: 2.5, w: 1.7, h: 0.4, fontSize: 18, bold: true, color: C.text2, align: "center" });
    txt(s, st.d, { x, y: 2.9, w: 1.7, h: 0.6, fontSize: 13, color: HEX.grayText, align: "center", valign: "top" });
    if (i < 4) s.addImage({ data: I.arrowBlue, x: x + 1.6, y: 1.7, w: 0.35, h: 0.3, altText: "next" });
  });
  txt(s, "Data", { x: 0.5, y: 3.75, w: 9, h: 0.35, fontSize: 14, bold: true, color: HEX.grayText });
  ["O*NET 31.0", "CareerOneStop", "Military public sources", "IPEDS / NCES schools"].forEach((d, i) => {
    const x = 0.5 + i * 2.3;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 4.15, w: 2.1, h: 0.7, rectRadius: 0.1, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: "Data chip " + (i + 1) });
    s.addImage({ data: I.db, x: x + 0.15, y: 4.33, w: 0.32, h: 0.32, altText: "database" });
    txt(s, d, { x: x + 0.55, y: 4.15, w: 1.5, h: 0.7, fontSize: 13, bold: true, color: C.text2, valign: "middle" });
  });
  s.addNotes("~40 s. Here's the flow. The user enters their military job: title, MOS, rank. The app suggests skills from the official MOS description, but the person confirms each one; nothing is added automatically. Then every one of 1,016 civilian occupations is scored, and for any target we break out the gaps: skills missing or held below the level the job needs. Finally, for a gap, it finds degree and certificate programs near their ZIP code plus online options, job centers and associations. Everything runs on O*NET, CareerOneStop, public military sources and federal school data, rebuilt into local SQLite databases.");

  // 5. Model
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Approach" });
  T(s, "Model: explainable, weighted scoring");
  s.addChart(pres.charts.DOUGHNUT, [{ name: "Weight", labels: ["Skills", "Knowledge", "Activities", "Tools", "Interests"], values: [30, 20, 20, 10, 10] }], {
    x: 0.4, y: 1.15, w: 4.0, h: 3.85, holeSize: 55, objectName: "Weights chart",
    chartColors: [HEX.navy, HEX.blue, HEX.blueDark, HEX.gold, "A9AEB1"],
    showTitle: true, title: "Category weights (%)", titleFontSize: 14, titleColor: HEX.navy, titleFontFace: "+mn-lt",
    showLegend: true, legendPos: "r", legendFontSize: 13, legendFontFace: "+mn-lt", legendColor: HEX.ink,
    showValue: true, showPercent: false, dataLabelColor: HEX.white, dataLabelFontSize: 13, dataLabelFontFace: "+mn-lt", dataLabelFontBold: true,
  });
  const cards = [
    { h: "Importance × level", d: "How much the job needs the skill × your level vs. the job's level", fill: C.text2 },
    { h: "+ Coverage", d: "Share of the job's important skills you actually hold", fill: C.accent1 },
    { h: "= Ranked careers", d: "50% relevance + 50% coverage, with points shown for each skill", fill: C.accent3 },
  ];
  cards.forEach((c, i) => {
    const y = 1.2 + i * 1.3;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 4.8, y, w: 4.7, h: 1.1, rectRadius: 0.1, fill: { color: c.fill }, line: { color: c.fill }, objectName: "Formula card " + (i + 1) });
    txt(s, [{ text: c.h, options: { fontSize: 20, bold: true, color: C.accent2, breakLine: true } }, { text: c.d, options: { fontSize: 14, color: C.background1 } }],
      { x: 5.0, y, w: 4.35, h: 1.1, valign: "middle" });
  });
  s.addNotes("~45 s. The score is fully explainable. For each skill the person holds, we multiply how important it is to the job (O*NET importance) by how well their level meets the job's level, capped at 100%. Those are averaged inside five categories, weighted skills 30, knowledge 20, activities 20, tools 10, interests 10. Relevance alone can over-reward one great skill, so the ranking blends it 50/50 with coverage: how much of the job's important profile the person actually holds. Education and certifications are checked as pass/fail requirements, not hidden bonus points. The weights are a hypothesis to test, not proven coefficients.");

  // 6. Results quantitative
  pres.addSection({ title: "Results" });
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Results" });
  T(s, "Results: national scale, fast answers");
  const stats = [
    ["1,016", "civilian occupations scored"], ["38,235", "military job codes, 6 branches"], ["86,387", "military → civilian links"],
    ["82,506", "skills, tasks & tools"], ["267,408", "school program offerings"], ["~0.2 s", "per discovery run"],
  ];
  stats.forEach(([n, l], i) => {
    const x = 0.5 + (i % 3) * 3.05, y = 1.25 + Math.floor(i / 3) * 1.85;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 2.85, h: 1.65, rectRadius: 0.1, fill: { color: i === 5 ? C.text2 : C.background2 }, line: { color: i === 5 ? C.text2 : C.background2 }, objectName: "Stat " + (i + 1) });
    txt(s, n, { x: x + 0.2, y: y + 0.2, w: 2.45, h: 0.75, fontSize: 36, bold: true, color: i === 5 ? C.accent2 : C.accent1 });
    txt(s, l, { x: x + 0.2, y: y + 0.95, w: 2.45, h: 0.5, fontSize: 15, color: i === 5 ? C.background1 : C.text2, valign: "top" });
  });
  s.addNotes("~30 s. Quantitatively, this isn't a toy dataset. The catalog covers all 1,016 O*NET occupations, over 38 thousand military codes across six branches with 86 thousand published military-to-civilian links, 82 thousand skills, tasks and tools, and 267 thousand school program offerings. A full discovery run scores every occupation in about 0.2 seconds on my laptop (a smoke test, not a formal benchmark).");

  // 7. Results qualitative
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Results" });
  T(s, "Same service, new skills, new career");
  const people = [
    { img: I.laptop, n: "Jordan Rivera", r: "Army 25B IT Specialist", v: "+ cybersecurity focus" },
    { img: I.medic, n: "Maya Thompson", r: "Army 68W Combat Medic", v: "+ paramedic focus" },
    { img: I.wrench, n: "Marcus Lee", r: "91B Mechanic → 92Y Supply", v: "+ diesel & fleet focus" },
  ];
  people.forEach((p, i) => {
    const x = 0.5 + i * 3.1;
    circle(s, x + 0.0, 1.25, 0.75, C.text2, "Person " + (i + 1));
    s.addImage({ data: p.img, x: x + 0.2, y: 1.45, w: 0.35, h: 0.35, altText: p.n });
    txt(s, [{ text: p.n, options: { fontSize: 17, bold: true, color: C.text2, breakLine: true } }, { text: p.r, options: { fontSize: 12, color: HEX.grayText } }],
      { x: x + 0.85, y: 1.2, w: 2.0, h: 0.85, valign: "middle" });
    [["Original", "[Top match]"], ["Variant", "[Top match]"]].forEach(([k, m], j) => {
      const y = 2.3 + j * 1.25;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 2.85, h: 1.05, rectRadius: 0.1, fill: { color: j ? "E1F3F8" : C.background2 }, line: { color: C.accent2, width: 1.5, dashType: "dash" }, objectName: `${p.n} ${k}` });
      txt(s, [{ text: k + (j ? "  " + p.v : ""), options: { fontSize: 12, bold: true, color: HEX.grayText, breakLine: true } }, { text: m, options: { fontSize: 18, bold: true, color: C.accent1 } }],
        { x: x + 0.15, y, w: 2.6, h: 1.05, valign: "middle" });
    });
  });
  txt(s, "Same military jobs, a few skills changed: each variant gets a different best match (automated test).", { x: 0.5, y: 4.85, w: 9, h: 0.3, fontSize: 11, italic: true, color: HEX.grayText });
  s.addNotes("~40 s. Qualitatively: three fictional demo profiles built the same way a real user would. Jordan is an Army IT specialist, Maya a combat medic, Marcus a mechanic who became a supply sergeant. Each has a variant with the same military jobs but a different emphasis, for example Jordan's variant drops hardware repair and adds network security skills and a CEH. The top career changes each time, which shows the ranking follows the person's confirmed skills, not just the job code. [Fill in each top match from Discover before presenting.]");

  // 8. Evaluation
  pres.addSection({ title: "Evaluation" });
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Evaluation" });
  T(s, "Evaluation: tested today, user study next");
  s.addChart(pres.charts.BAR, [
    { name: "Earned", labels: ["Automation skill", "Experience", "Change planning"], values: [48, 10, 10] },
    { name: "Possible", labels: ["Automation skill", "Experience", "Change planning"], values: [60, 20, 20] },
  ], {
    x: 0.4, y: 1.15, w: 4.6, h: 3.1, barDir: "bar", barGrouping: "clustered", objectName: "Posting check chart",
    chartColors: [HEX.blue, HEX.grayMid], showTitle: true, title: "Posting check example: 68 / 100", titleFontSize: 14, titleColor: HEX.navy, titleFontFace: "+mn-lt",
    showLegend: true, legendPos: "b", legendFontSize: 12, legendFontFace: "+mn-lt", legendColor: HEX.ink,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt", dataLabelColor: HEX.ink,
    catAxisLabelColor: HEX.ink, catAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt", valAxisHidden: true,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, catAxisOrientation: "maxMin",
  });
  s.addImage({ data: I.warn, x: 0.55, y: 4.4, w: 0.32, h: 0.32, altText: "warning" });
  txt(s, "Missing required credential still flagged", { x: 1.0, y: 4.35, w: 4.0, h: 0.42, fontSize: 14, bold: true, color: C.accent4, valign: "middle" });
  circle(s, 5.4, 1.2, 0.6, C.accent5, "Tests icon");
  s.addImage({ data: I.clip, x: 5.55, y: 1.35, w: 0.3, h: 0.3, altText: "tests" });
  txt(s, [{ text: "130 automated tests", options: { fontSize: 20, bold: true, color: C.text2, breakLine: true } }, { text: "+ 5 UI test suites: math, data joins, edge cases", options: { fontSize: 13, color: HEX.grayText } }],
    { x: 6.15, y: 1.1, w: 3.35, h: 0.8, valign: "middle" });
  txt(s, "Planned user study (results TBD)", { x: 5.4, y: 2.15, w: 4.1, h: 0.35, fontSize: 14, bold: true, color: C.text2 });
  [["nDCG@10", "[__]"], ["Precision@10", "[__]"], ["Expert gap agreement", "[__]"], ["User usefulness", "[__]"]].forEach(([k, v], i) => {
    const x = 5.4 + (i % 2) * 2.1, y = 2.6 + Math.floor(i / 2) * 1.1;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 1.95, h: 0.95, rectRadius: 0.08, fill: { color: C.background1 }, line: { color: C.accent2, width: 1.5, dashType: "dash" }, objectName: "Metric " + (i + 1) });
    txt(s, [{ text: v, options: { fontSize: 20, bold: true, color: C.accent1, breakLine: true } }, { text: k, options: { fontSize: 12, color: HEX.grayText } }],
      { x: x + 0.12, y, w: 1.75, h: 0.95, valign: "middle" });
  });
  s.addNotes("~40 s. How do I know it works? Today it's verified by 130 automated Python tests and 5 UI test suites covering the scoring math, data joins, duplicates and unknown evidence. The chart is the posting check on a sample listing: 68 out of 100 with partial credit, and the missing required credential still shows as missing; a high score can't hide it. Honest limits: the category weights are a hypothesis, and the 31,785 MOS-to-skill suggestions are unreviewed, which is why users confirm each one. Next is a consented user study measuring ranking quality (nDCG and precision at 10), expert agreement on gaps, and usefulness. [Replace the blanks if you have results; confirm the current pass count.]");

  // 9. Demo
  pres.addSection({ title: "Product demo" });
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Product demo" });
  T(s, "Product demo");
  frame(s, 0.5, 1.2, 6.0, 3.375, "Video demo here (~60 s)", I.video, "Video placeholder");
  frame(s, 6.8, 1.2, 2.7, 1.6, "Screenshot: Discover", I.image, "Screenshot placeholder 1");
  frame(s, 6.8, 2.975, 2.7, 1.6, "Screenshot: Gap breakdown", I.image, "Screenshot placeholder 2");
  s.addNotes("~70 s including video. Play the demo: load the Jordan Rivera demo profile, show Discover ranking careers, open Compare on one career to show the gap breakdown, then Close gaps to show nearby programs. Delete the dashed frames once you insert your video (Insert > Video) and screenshots.");

  // 10. Extra screenshots
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Product demo" });
  T(s, "Inside the app");
  [["Compare careers", "Screenshot 3"], ["Check a posting", "Screenshot 4"], ["Close gaps: schools & job centers", "Screenshot 5"]].forEach(([c, n], i) => {
    const x = 0.5 + i * 3.1;
    frame(s, x, 1.2, 2.8, 2.9, n, I.image, n + " placeholder");
    txt(s, c, { x, y: 4.25, w: 2.8, h: 0.6, fontSize: 16, bold: true, color: C.text2, align: "center", valign: "top" });
  });
  s.addNotes("Optional, ~20 s, or skip if the video covers it. Quick tour of the other three features: compare up to four careers side by side, score a real job posting with a mandatory checklist, and find programs, job centers and associations to close a gap.");

  // 11. Q&A
  pres.addSection({ title: "Questions" });
  s = pres.addSlide({ masterName: "Dark title", sectionTitle: "Questions" });
  circle(s, 0.6, 0.55, 0.85, C.accent2, "Q&A circle");
  s.addImage({ data: I.comments, x: 0.8, y: 0.75, w: 0.45, h: 0.45, altText: "Questions" });
  s.addText("Thank you · Questions?", { placeholder: "title" });
  s.addText("Confirmed skills → ranked careers → a plan to close the gap", { placeholder: "body" });
  txt(s, "Samuel Smith  ·  [email or repo link]", { x: 0.6, y: 4.5, w: 8.8, h: 0.4, fontSize: 16, color: C.background1, objectName: "Contact line" });
  s.addNotes("~10 s, then 2 min Q&A. Likely questions: Where do the weights come from? (A starting hypothesis from O*NET/OPM structure; the user study will test them against equal weights.) Is this a hiring predictor? (No, it's career exploration plus a gap list.) How are MOS skills found? (From public MOS descriptions, suggested, then confirmed by the user.) Where is data stored? (Locally in the browser; nothing is sent to a server beyond scoring requests on the user's own machine.)");

  const out = "/home/user/deck/gap-analysis-capstone.pptx";
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
