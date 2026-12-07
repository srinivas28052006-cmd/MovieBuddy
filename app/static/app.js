const messagesEl = document.getElementById("messages");
const formEl = document.getElementById("chat-form");
const inputEl = document.getElementById("chat-input");
const sendBtn = document.getElementById("send-btn");
const promptBtns = document.querySelectorAll(".prompt-chip");

let inFlight = false;
const sessionId =
  typeof crypto !== "undefined" && crypto.randomUUID
    ? crypto.randomUUID()
    : `sess_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;

function setLoading(loading) {
  inFlight = loading;
  sendBtn.disabled = loading;
  sendBtn.textContent = loading ? "Searching..." : "Find Picks";
  promptBtns.forEach((btn) => {
    btn.disabled = loading;
  });
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function renderPickCard(pick) {
  const card = el(
    "article",
    "rounded-lg bg-surface-container-high border border-outline-variant p-4 flex flex-col sm:flex-row gap-4"
  );

  // Poster thumbnail with fallback
  const posterBox = el(
    "div",
    "w-24 sm:w-28 aspect-[2/3] shrink-0 rounded bg-surface-container border border-outline-variant overflow-hidden flex items-center justify-center"
  );
  const fallback = el(
    "div",
    "flex flex-col items-center justify-center gap-1 text-on-surface-variant p-2 text-center"
  );
  fallback.appendChild(el("span", "material-symbols-outlined text-2xl", "movie"));
  fallback.appendChild(el("span", "text-[11px]", "No poster"));

  if (pick.poster_url) {
    fallback.classList.add("hidden");
    const img = el("img", "w-full h-full object-cover");
    img.src = pick.poster_url;
    img.alt = `${pick.title || "Title"} poster`;
    img.addEventListener("error", () => {
      img.style.display = "none";
      fallback.classList.remove("hidden");
    });
    posterBox.appendChild(img);
  }
  posterBox.appendChild(fallback);
  card.appendChild(posterBox);

  // Content column
  const body = el("div", "flex-1 min-w-0 flex flex-col gap-2.5");

  // Top Row: Title (Year) + Rating
  const topRow = el("div", "flex flex-wrap items-start justify-between gap-2");
  const titleEl = el("h2", "font-headline text-lg sm:text-xl text-on-surface");
  titleEl.appendChild(document.createTextNode(pick.title || "Untitled"));
  if (pick.release_year) {
    titleEl.appendChild(
      el("span", "text-on-surface-variant font-body text-base tabular-nums ml-1.5", `(${pick.release_year})`)
    );
  }
  topRow.appendChild(titleEl);

  if (pick.rating !== null && pick.rating !== undefined) {
    topRow.appendChild(
      el(
        "span",
        "inline-flex items-center rounded-full bg-primary-container border border-primary px-2.5 py-0.5 text-on-primary-container text-xs font-medium tabular-nums shrink-0",
        `★ ${pick.rating}/10`
      )
    );
  }
  body.appendChild(topRow);

  // Badges: Type, Language, Runtime/Seasons, Certificate
  const badges = el("div", "flex flex-wrap items-center gap-1.5");
  const badgeCls =
    "inline-flex items-center rounded-full bg-surface-container border border-outline-variant px-2.5 py-0.5 text-on-surface-variant text-xs font-medium";
  if (pick.type) badges.appendChild(el("span", badgeCls, pick.type));
  if (pick.language) badges.appendChild(el("span", badgeCls, pick.language));
  if (pick.type === "Movie" && pick.runtime_min) {
    badges.appendChild(el("span", `${badgeCls} tabular-nums`, `${pick.runtime_min} min`));
  } else if (pick.type === "Series" && pick.seasons) {
    badges.appendChild(
      el("span", `${badgeCls} tabular-nums`, `${pick.seasons} season${pick.seasons > 1 ? "s" : ""}`)
    );
  }
  if (pick.certification_in) {
    badges.appendChild(el("span", badgeCls, pick.certification_in));
  }
  body.appendChild(badges);

  // Genres & Director/Creator
  const metaParts = [];
  if (pick.genres) metaParts.push(pick.genres);
  if (pick.director_or_creator) metaParts.push(`By ${pick.director_or_creator}`);
  if (metaParts.length > 0) {
    body.appendChild(el("p", "text-xs text-on-surface-variant", metaParts.join(" • ")));
  }

  // Hook
  if (pick.hook) {
    body.appendChild(el("p", "text-sm italic text-on-surface", `"${pick.hook}"`));
  }

  // Why it matches
  if (pick.why_it_matches) {
    const whyBox = el("div", "rounded bg-surface-container border border-outline-variant px-3 py-2");
    const whyP = el("p", "text-xs sm:text-sm text-on-surface");
    whyP.appendChild(el("span", "font-semibold text-primary", "Why it matches: "));
    whyP.appendChild(document.createTextNode(pick.why_it_matches));
    whyBox.appendChild(whyP);
    body.appendChild(whyBox);
  }

  // Where to watch in India
  const watchWrap = el("div", "flex flex-col gap-1.5 pt-0.5");
  watchWrap.appendChild(el("span", "text-xs font-medium text-on-surface-variant", "Where to watch in India"));
  const pills = el("div", "flex flex-wrap items-center gap-2");
  const opts = pick.where_to_watch || [];
  if (opts.length > 0) {
    opts.forEach((w) => {
      const isFree = (w.access_type || "").toLowerCase().includes("free");
      const pill = el(
        "span",
        `inline-flex items-center gap-1.5 rounded-full bg-surface-container border border-outline-variant px-3 py-1 text-xs tabular-nums ${
          isFree ? "text-on-surface" : "text-on-surface-variant"
        }`
      );
      if (isFree) {
        pill.appendChild(el("span", "w-1.5 h-1.5 rounded-full bg-success"));
      }
      pill.appendChild(document.createTextNode(`${w.platform_group} • ${w.access_type} • as of ${w.as_of}`));
      pills.appendChild(pill);
    });
  } else {
    const dateNote = pick.data_as_of ? ` (checked ${pick.data_as_of})` : "";
    pills.appendChild(
      el(
        "span",
        "text-xs text-on-surface-variant",
        `No current India streaming/rental options in dataset${dateNote}`
      )
    );
  }
  watchWrap.appendChild(pills);
  body.appendChild(watchWrap);

  // TMDB link
  if (pick.tmdb_url) {
    const linkWrap = el("div", "pt-1");
    const link = el(
      "a",
      "inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline",
      "View on TMDB ↗"
    );
    link.href = pick.tmdb_url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    linkWrap.appendChild(link);
    body.appendChild(linkWrap);
  }

  card.appendChild(body);
  return card;
}

function appendUserMessage(text) {
  const row = el("div", "flex justify-end");
  const bubble = el(
    "div",
    "max-w-2xl rounded-xl bg-surface-container-high border border-outline-variant px-4 py-3 text-sm text-on-surface",
    text
  );
  row.appendChild(bubble);
  messagesEl.appendChild(row);
  row.scrollIntoView({ behavior: "smooth", block: "end" });
}

function appendBotMessage(data) {
  const row = el("div", "flex justify-start");
  const container = el(
    "article",
    "w-full rounded-xl bg-surface-container border border-outline-variant p-4 sm:p-6 flex flex-col gap-4"
  );

  const header = el("div", "flex flex-wrap items-center justify-between gap-2");
  header.appendChild(el("p", "text-sm sm:text-base text-on-surface", data.reply || "Here are your picks:"));

  if (data.latency_ms !== undefined) {
    const status = el(
      "span",
      "inline-flex items-center gap-1.5 rounded-full bg-surface-container-high border border-outline-variant px-2.5 py-0.5 text-on-surface-variant text-xs tabular-nums"
    );
    status.appendChild(el("span", "w-1.5 h-1.5 rounded-full bg-success"));
    status.appendChild(document.createTextNode(`Answered in ${(data.latency_ms / 1000).toFixed(2)}s`));
    header.appendChild(status);
  }
  container.appendChild(header);

  if (Array.isArray(data.picks) && data.picks.length > 0) {
    const stack = el("div", "flex flex-col gap-4");
    data.picks.forEach((p) => stack.appendChild(renderPickCard(p)));
    container.appendChild(stack);
  }

  row.appendChild(container);
  messagesEl.appendChild(row);
  row.scrollIntoView({ behavior: "smooth", block: "end" });
}

async function submitQuery(query) {
  const trimmed = query.trim();
  if (!trimmed || inFlight) return;

  appendUserMessage(trimmed);
  inputEl.value = "";
  setLoading(true);

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: trimmed, session_id: sessionId }),
    });
    if (!resp.ok) {
      throw new Error(`Server returned ${resp.status}`);
    }
    const data = await resp.json();
    appendBotMessage(data);
  } catch (err) {
    appendBotMessage({
      reply: "Sorry, something went wrong while searching. Please try again in a moment.",
      picks: [],
    });
  } finally {
    setLoading(false);
    inputEl.focus();
  }
}

formEl.addEventListener("submit", (e) => {
  e.preventDefault();
  submitQuery(inputEl.value);
});

promptBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const prompt = btn.getAttribute("data-prompt") || btn.textContent;
    submitQuery(prompt);
  });
});
