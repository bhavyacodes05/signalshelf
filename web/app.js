"use strict";

const byId = (id) => document.getElementById(id);
const interests = new Set();
let chosenMethod = "personalized";
let generation = 0;
let maxTags = 0;
let labels = new Map();

function node(name, value, className) {
  const element = document.createElement(name);
  if (value != null) element.textContent = value;
  if (className) element.className = className;
  return element;
}

async function json(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

function controls() {
  for (const chip of byId("topics").querySelectorAll("button")) {
    const included = interests.has(chip.dataset.id);
    chip.setAttribute("aria-pressed", String(included));
    chip.disabled = !included && interests.size >= maxTags;
  }
  byId("selected").textContent = `${interests.size} of ${maxTags} selected`;
  byId("reset").disabled = !interests.size;
  for (const mode of ["personalized", "popular"]) {
    byId(mode).setAttribute("aria-pressed", String(mode === chosenMethod));
  }
}

function card(item) {
  const li = node("li");
  const heading = node("div", null, "card-head");
  heading.append(node("span", String(item.rank).padStart(2, "0"), "rank"),
    node("span", `${item.label} · ${item.minutes} min`, "topic-label"));
  li.append(heading, node("h3", item.title), node("p", item.description, "description"),
    node("div", item.reasons.join(" · "), "card-foot"));
  return li;
}

async function refresh() {
  controls();
  const current = ++generation;
  const params = new URLSearchParams({method: chosenMethod});
  for (const interest of interests) params.append("tag", interest);
  try {
    const data = await json(`/api/recommendations?${params}`);
    if (current !== generation) return;
    byId("summary").textContent = !data.tags.length
      ? "No interests yet. Showing the popularity baseline."
      : data.method === "personalized"
        ? `Ranked from your declared interests: ${data.tags.map((tag) => labels.get(tag)).join(", ")}.`
        : "Baseline: the same mock-popularity ranking is shown to every reader.";
    byId("recommendations").replaceChildren(...data.items.map(card));
  } catch (error) {
    if (current !== generation) return;
    byId("summary").textContent = "Couldn’t load the shelf. Try adjusting a tag or reload the page.";
    byId("recommendations").replaceChildren();
  }
}

async function start() {
  const data = await json("/api/meta");
  maxTags = data.max_tags;
  labels = new Map(data.topics.map(({id, label}) => [id, label]));
  for (const {id, label, code} of data.topics) {
    const button = node("button");
    button.type = "button";
    button.dataset.id = id;
    button.append(node("small", code), document.createTextNode(label));
    button.firstChild.setAttribute("aria-hidden", "true");
    button.addEventListener("click", () => {
      if (interests.has(id)) interests.delete(id);
      else if (interests.size < maxTags) interests.add(id);
      refresh();
    });
    byId("topics").append(button);
  }
  byId("reset").addEventListener("click", () => {
    interests.clear();
    refresh();
    byId("topics").querySelector("button").focus();
  });
  for (const mode of ["personalized", "popular"]) {
    byId(mode).addEventListener("click", () => { chosenMethod = mode; refresh(); });
  }
  const metrics = data.metrics;
  byId("evaluation-detail").textContent =
    `${metrics.training_users} mock training readers · ${metrics.evaluated_users} separate evaluation readers`;
  for (const [key, label] of [["ndcg", "NDCG"], ["recall", "Recall"]]) {
    const stat = node("article", null, "metric");
    const values = node("div");
    values.append(node("strong", `${(100 * metrics.methods.personalized[key]).toFixed(1)}%`),
      node("span", `vs ${(100 * metrics.methods.popular[key]).toFixed(1)}% popular`));
    stat.append(node("h3", `${label}@${metrics.k}`), values);
    byId("metrics").append(stat);
  }
  await refresh();
}

start().catch(() => { byId("summary").textContent = "Couldn’t start the demo. Check that the local server is running and reload."; });
