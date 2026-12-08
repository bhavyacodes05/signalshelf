"use strict";

const byId = (id) => document.getElementById(id);
const interests = new Set();
const feedback = new Map();
let chosenMethod = "personalized";
let generation = 0;
let maxTags = 0;
let maxFeedback = 0;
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
  byId("diverse").disabled = chosenMethod !== "personalized";
  for (const mode of ["personalized", "popular"]) {
    byId(mode).setAttribute("aria-pressed", String(mode === chosenMethod));
  }
  byId("reset-feedback").disabled = !feedback.size;
  const tokens = [...feedback].map(([id, {action, title}]) => {
    const button = node("button", `${action === "like" ? "+" : "−"} ${title} ×`);
    button.type = "button";
    button.setAttribute("aria-label", `Undo ${action === "like" ? "like" : "hide"}: ${title}`);
    button.addEventListener("click", () => {
      feedback.delete(id);
      refresh();
      byId("personalized").focus();
    });
    return button;
  });
  byId("feedback-list").replaceChildren(...tokens);
  byId("feedback-hint").textContent = chosenMethod === "popular"
    ? "The baseline ignores all feedback and topic mixing."
    : feedback.size >= maxFeedback
      ? "Feedback limit reached. Undo an item to add another."
      : "Like a card to boost its topic, or hide it to remove it. This clears when you reload.";
}

function actionButton(action, item) {
  const isLiked = feedback.get(item.id)?.action === "like";
  const title = action === "like" ? `${isLiked ? "Liked" : "More like this"}` : "Hide";
  const button = node("button", title);
  button.type = "button";
  button.setAttribute("aria-label", `${title}: ${item.title}`);
  if (action === "like") button.setAttribute("aria-pressed", String(isLiked));
  button.disabled = !feedback.has(item.id) && feedback.size >= maxFeedback;
  button.addEventListener("click", () => {
    if (feedback.get(item.id)?.action === action) feedback.delete(item.id);
    else feedback.set(item.id, {action, title: item.title});
    refresh(true);
  });
  return button;
}

function card(item) {
  const li = node("li");
  li.dataset.item = item.id;
  const heading = node("div", null, "card-head");
  heading.append(node("span", String(item.rank).padStart(2, "0"), "rank"),
    node("span", `${item.label} · ${item.minutes} min`, "topic-label"));
  li.append(heading, node("h3", item.title), node("p", item.description, "description"),
    node("div", item.reasons.join(" · "), "card-foot"));
  if (chosenMethod === "personalized") {
    const comparison = node("div", null, "comparison");
    comparison.append(node("span", `Popular #${item.popularity_rank}`),
      node("span", `Before feedback/mix #${item.cold_start_rank}`));
    const actions = node("div", null, "card-actions");
    actions.append(actionButton("like", item), actionButton("hide", item));
    li.append(comparison, actions);
  }
  return li;
}

async function refresh(focusResults = false) {
  controls();
  const current = ++generation;
  const params = new URLSearchParams({method: chosenMethod, diverse: byId("diverse").checked ? "1" : "0"});
  for (const interest of interests) params.append("tag", interest);
  for (const [id, {action}] of feedback) params.append(action, id);
  try {
    const data = await json(`/api/recommendations?${params}`);
    if (current !== generation) return;
    const applied = data.applied_feedback;
    let summary = data.requested_method === "popular"
      ? "Baseline: the same mock-popularity ranking is shown to every reader."
      : !data.tags.length && !applied.liked
        ? "No interests yet. Starting from the popularity baseline."
        : !data.tags.length
          ? "Ranked using the topics of your liked cards."
          : `Ranked from your declared interests: ${data.tags.map((tag) => labels.get(tag)).join(", ")}.`;
    if (applied.liked || applied.hidden || applied.diverse) {
      const changes = [applied.liked && `${applied.liked} liked`, applied.hidden && `${applied.hidden} hidden`,
        applied.diverse && "topic mix on"].filter(Boolean);
      summary += ` Session settings: ${changes.join(", ")}.`;
    }
    byId("summary").textContent = summary;
    byId("recommendations").replaceChildren(...data.items.map(card));
    if (focusResults) byId("shelf-title").focus();
  } catch (error) {
    if (current !== generation) return;
    byId("summary").textContent = "Couldn’t load the shelf. Try adjusting a tag or reload the page.";
    byId("recommendations").replaceChildren();
  }
}

function renderMetrics(metrics) {
  const count = Number(byId("cohort").value);
  const slice = count ? metrics.slices.find((item) => item.tags === count) : metrics;
  byId("evaluation-detail").textContent =
    `${slice.evaluated_users} of ${metrics.evaluated_users} separate evaluation readers · ${metrics.training_users} mock training readers`;
  const percent = (score) => score == null ? "—" : `${(100 * score).toFixed(1)}%`;
  const cards = [["ndcg", "NDCG"], ["recall", "Recall"]].map(([key, label]) => {
    const stat = node("article", null, "metric");
    const values = node("div");
    values.append(node("strong", percent(slice.methods.personalized[key])),
      node("span", `vs ${percent(slice.methods.popular[key])} popular`));
    stat.append(node("h3", `${label}@${metrics.k}`), values);
    return stat;
  });
  byId("metrics").replaceChildren(...cards);
}

async function start() {
  const data = await json("/api/meta");
  maxTags = data.max_tags;
  maxFeedback = data.max_feedback;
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
  byId("reset-feedback").addEventListener("click", () => {
    feedback.clear();
    refresh();
    byId("personalized").focus();
  });
  for (const preset of document.querySelectorAll("[data-profile]")) {
    preset.addEventListener("click", () => {
      interests.clear();
      for (const tag of preset.dataset.profile.split(",")) interests.add(tag);
      chosenMethod = "personalized";
      refresh();
    });
  }
  for (const mode of ["personalized", "popular"]) {
    byId(mode).addEventListener("click", () => { chosenMethod = mode; refresh(); });
  }
  byId("diverse").addEventListener("change", () => refresh());
  byId("cohort").addEventListener("change", () => renderMetrics(data.metrics));
  renderMetrics(data.metrics);
  await refresh();
}

start().catch(() => { byId("summary").textContent = "Couldn’t start the demo. Check that the local server is running and reload."; });
