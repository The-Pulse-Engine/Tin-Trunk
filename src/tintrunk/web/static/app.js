"use strict";

// Messages come from other people and can contain HTML, so this file uses textContent and never
// innerHTML.

const $ = (id) => document.getElementById(id);

// Keep the token in memory only, and take it out of the address bar and the history.
const token = new URLSearchParams(location.search).get("token") || "";
history.replaceState(null, "", "/");

function add(parent, tag, text, className) {
  const e = document.createElement(tag);
  e.textContent = text;
  if (className) e.className = className;
  parent.append(e);
  return e;
}

async function call(path, body) {
  const res = await fetch("/api/" + path, {
    method: "POST",
    headers: { "X-Trunk-Token": token },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await res.text());
  return res;
}

function message(parent, hit) {
  const li = add(parent, "li", "");
  add(li, "p", hit.chat ? hit.sender + " in " + hit.chat : hit.sender, "who");
  const when = new Date(hit.sent_at).toLocaleString();
  add(li, "p", hit.app ? when + ", " + hit.app : when, "when");
  add(li, "p", hit.body, "body");
  return li;
}

function result(list, hit) {
  const item = add(list, "li", "");
  const thread = add(item, "ol", "", "thread");
  const match = message(thread, hit);
  match.className = "result";
  match.tabIndex = 0;
  match.setAttribute("role", "button");
  match.setAttribute("aria-expanded", "false");
  const label = [...match.children].map((e) => e.textContent).join(". ");
  match.setAttribute("aria-label", label + ". Press Enter to show context.");
  const button = add(item, "button", "Show context");
  const error = add(item, "p", "");
  error.setAttribute("role", "status");
  let before = hit.id;
  let after = hit.id;

  async function expand() {
    if (button.disabled || button.hidden) return;
    button.disabled = true;
    error.textContent = "";
    try {
      const res = await call("context", { before, after });
      const page = await res.json();
      const earlier = document.createDocumentFragment();
      for (const row of page.before) message(earlier, row);
      thread.prepend(earlier);
      for (const row of page.after) message(thread, row);
      before = page.before[0]?.id ?? before;
      after = page.after.at(-1)?.id ?? after;
      match.classList.add("match");
      match.setAttribute("aria-current", "true");
      match.setAttribute("aria-expanded", "true");
      const more = page.more ? " Press Enter to show more context." : "";
      match.setAttribute("aria-label", label + ". Context shown." + more);
      button.textContent = "Show more";
      button.hidden = !page.more;
      match.scrollIntoView({ block: "center" });
    } catch (err) {
      error.textContent = err.message;
    } finally {
      button.disabled = false;
    }
  }
  match.addEventListener("click", expand);
  button.addEventListener("click", expand);
}

function show(hits) {
  $("results").replaceChildren();
  $("message").textContent = hits.length ? hits.length + " messages" : "No message found.";
  let list;
  let heading = "";
  for (const hit of hits) {
    const section = hit.level === 4 ? "Parts of words" : "Other spellings";
    if (hit.level > 1 && section !== heading) {
      heading = section;
      list = null;
      add($("results"), "h2", heading);
    }
    list = list || add($("results"), "ol", "");
    result(list, hit);
  }
}

$("search").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await call("search", Object.fromEntries(new FormData(e.target)));
    show(await res.json());
  } catch (err) {
    $("results").replaceChildren();
    $("message").textContent = err.message;
  }
});

$("quit").addEventListener("click", async () => {
  try {
    await call("quit", {});
    document.querySelector("main").replaceChildren();
    add(document.querySelector("main"), "p", "Tin Trunk has stopped. You can close this tab.");
    $("quit").hidden = true;
  } catch (err) {
    $("message").textContent = err.message;
  }
});

const query = document.querySelector('[name="query"]');

function typing(target) {
  return target.closest(
    'textarea, select, [contenteditable="true"], input:not([type="checkbox"])'
  );
}

function focusSearch() {
  query.focus();
  query.select();
}

document.addEventListener("keydown", (e) => {
  if (!query.isConnected) return; // the page is empty after Quit
  if (e.key === "Escape") {
    if ($("shortcuts").open) return;
    e.preventDefault();
    if (e.target === query) query.blur();
    else focusSearch();
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey || typing(e.target)) return;
  const results = [...document.querySelectorAll(".result")];
  const current = e.target.closest(".result");
  if (e.key === "/") {
    e.preventDefault();
    focusSearch();
  } else if (e.key === "?") {
    e.preventDefault();
    if (!$("shortcuts").open) $("shortcuts").showModal();
  } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    if (!results.length) return;
    e.preventDefault();
    const i = results.indexOf(current);
    const step = e.key === "ArrowDown" ? 1 : -1;
    const next =
      i < 0
        ? step > 0
          ? 0
          : results.length - 1
        : Math.min(results.length - 1, Math.max(0, i + step));
    results[next].focus();
  } else if ((e.key === "Enter" || e.key === " ") && current) {
    e.preventDefault();
    current.click();
  }
});
