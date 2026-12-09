const fieldIds = ["school", "q", "type", "degree", "zip", "zip_scope", "delivery", "school_type"];
const byId = (id) => document.getElementById(id);
const node = (tag, text, className) => {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (className) element.className = className;
  return element;
};
const initial = new URLSearchParams(location.search);
const jobSoc = initial.get("soc") || "";
let requestVersion = 0;
for (const id of fieldIds) if (initial.has(id)) byId(id).value = initial.get(id);
byId("job-filter").hidden = !jobSoc;
byId("limit-job").checked = Boolean(jobSoc);
byId("job-context").textContent = jobSoc ? `Occupation ${jobSoc}. Turn this off to explore the entire catalog.` : "";

function parameters(page) {
  const query = new URLSearchParams();
  for (const id of fieldIds) if (byId(id).value.trim()) query.set(id, byId(id).value.trim());
  if (jobSoc && byId("limit-job").checked) query.set("soc", jobSoc);
  query.set("page", page);
  return query;
}

// Shows US numbers as (877) 445-7180 instead of a run of digits; anything else stays as listed.
function formatPhone(phone) {
  const digits = phone.replace(/\D/g, "").replace(/^1(?=\d{10}$)/, "");
  return digits.length === 10 ? `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}` : phone.trim();
}

function webLink(text, url, context = "", note = "") {
  const link = node("a", text);
  // Screen-reader link lists show links out of context, so name the provider each link belongs to.
  if (context) link.append(node("span", " " + context, "visually-hidden"));
  if (note) link.append(node("span", " " + note));
  link.href = url;
  // Only websites open in a new tab; tel: and mailto: hand off to the phone or mail app.
  if (/^https?:/i.test(url)) { link.target = "_blank"; link.rel = "noopener noreferrer"; }
  return link;
}

function resultRow(item) {
  const row = node("article", null, "resource-option");
  // Official CIP subject titles end with a period ("Information Technology."); it reads as a typo in a heading.
  const title = item.kind === "professional_certification" ? item.title : String(item.title).replace(/\.$/, "");
  row.append(node("h3", title), node("p", item.school), node("p", item.award_title, "muted hint"));
  const delivery = {all: "All programs in this subject and award group reported fully distance-deliverable.",
    some: "At least one program in this subject and award group reported fully distance-deliverable.",
    none: "On-site coursework required; confirm the teaching location with the school.",
    unknown: "Delivery format unconfirmed; contact the provider."};
  row.append(node("p", delivery[item.online_status], "hint"));
  if (item.cip_code) row.append(node("p", `Subject code: ${item.cip_code}`, "muted hint"));
  const address = [item.address, item.city, item.state, item.postal_code].filter(Boolean).join(", ");
  if (address) row.append(node("p", address, "hint"));
  const links = node("div", null, "resource-links");
  const provider = item.school ? "for " + item.school : "";
  if (item.url) links.append(webLink("Explore provider website", item.url, provider, "(opens new tab)"));
  if (item.phone) {
    const phone = String(item.phone);
    if (/^[+()\d\s.\-]+$/.test(phone)) links.append(webLink("Call " + formatPhone(phone), "tel:" + phone.replace(/[^+\d]/g, ""), item.school ? "at " + item.school : ""));
    else row.append(node("p", "Phone: " + phone, "hint"));
  }
  if (item.email && /^[^\s@;]+@[^\s@;]+\.[^\s@;]+$/.test(item.email)) links.append(webLink("Email " + item.email, "mailto:" + item.email));
  row.append(links, node("p", item.source, "muted hint"));
  return row;
}

async function search(page = 1, previousQuery = null) {
  if (!byId("directory-search").reportValidity()) return;
  const version = ++requestVersion;
  const query = previousQuery ? new URLSearchParams(previousQuery) : parameters(page);
  query.set("page", page);
  byId("directory-status").textContent = "Searching the directory…";
  byId("directory-results").replaceChildren();
  byId("directory-pagination").replaceChildren();
  byId("directory-results").setAttribute("aria-busy", "true");
  try {
    let response;
    try { response = await fetch("/api/directory?" + query); }
    catch { throw new Error("The directory could not be reached. Check that the Career Match launcher is still running."); }
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !Array.isArray(data.options)) throw new Error(data.error || "Directory search failed.");
    if (version !== requestVersion) return;
    query.set("page", data.page);
    history.replaceState(null, "", "/directory?" + query);
    byId("directory-status").textContent = data.total
      ? `Showing ${(data.page - 1) * 10 + 1}–${Math.min(data.page * 10, data.total)} of ${data.total.toLocaleString()} results · Page ${data.page} of ${data.pages}`
      : "No results match these filters. Try another ZIP code, broaden the subject, or clear filters.";
    if (jobSoc) byId("job-context").textContent = data.occupation
      ? `${data.occupation} · ${jobSoc}. Turn this off to explore the entire catalog.`
      : "All catalog subjects are included. Turn this on to return to the job’s subjects.";
    byId("directory-results").append(...data.options.map(resultRow));
    // A single page has nowhere to go, so show no paging controls rather than two disabled buttons.
    byId("directory-pagination").hidden = !data.has_previous && !data.has_next;
    for (const [label, target, enabled] of [["Previous 10", data.page - 1, data.has_previous], ["Next 10", data.page + 1, data.has_next]]) {
      const button = node("button", label, "secondary");
      button.type = "button"; button.disabled = !enabled;
      button.addEventListener("click", async () => {await search(target, query); byId("directory-title").focus();});
      byId("directory-pagination").append(button);
    }
  } catch (error) {
    if (version === requestVersion) byId("directory-status").textContent = error.message + " Try Search directory again.";
  } finally {
    if (version === requestVersion) byId("directory-results").setAttribute("aria-busy", "false");
  }
}
byId("directory-title").tabIndex = -1;
byId("directory-search").addEventListener("submit", (event) => {event.preventDefault(); search(1);});
byId("reset-directory").addEventListener("click", () => {
  byId("directory-search").reset();
  for (const id of fieldIds) byId(id).value = id === "zip_scope" ? "exact" : "";
  byId("limit-job").checked = false;
  search(1);
});
search(initial.get("page") || 1);
