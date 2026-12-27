      const $ = (id) => document.getElementById(id);
      const params = new URL(location.href).searchParams;
      let view = ["today", "unread", "later"].includes(params.get("view"))
          ? params.get("view")
          : "today",
        group = params.get("group") || "",
        projects = params.get("projects") === "1",
        savedFilter = ["all", "week", "stale", "notes"].includes(
          params.get("saved"),
        )
          ? params.get("saved")
          : "all",
        currentWeek = "",
        offset = 0,
        version = 0,
        items = [],
        loading = false,
        wasCollecting = false,
        undo = null,
        noticeTimer,
        feedbackSnapshot = null,
        feedbackBusy = false;
      $("includeProjects").checked = projects;
      $("savedFilter").value = savedFilter;
      $("savedFilter").onchange = () => {
        savedFilter = $("savedFilter").value;
        syncUrl();
        load();
      };
      $("todayDate").textContent = new Date().toLocaleDateString("zh-TW", {
        timeZone: "Asia/Taipei",
        month: "long",
        day: "numeric",
        weekday: "long",
      });
      function el(tag, text, cls) {
        const n = document.createElement(tag);
        if (text != null) n.textContent = text;
        if (cls) n.className = cls;
        return n;
      }
      function articleUrl(uid) {
        return (
          "/?" +
          new URLSearchParams({
            event: uid,
            q: "",
            filter: "all",
            reading: "all",
          })
        );
      }
      async function api(path, options = {}) {
        let response;
        try {
          response = await fetch(path, {
            ...options,
            headers: { "Content-Type": "application/json" },
            signal: AbortSignal.timeout(40000),
          });
        } catch {
          throw Error("連線較慢或已中斷，請稍後重試。");
        }
        const data = await response.json().catch(() => ({}));
        if (!response.ok)
          throw Error(
            typeof data.detail === "string"
              ? data.detail
              : "操作失敗，請確認欄位後重試。",
          );
        return data;
      }
      function status(text) {
        $("pageStatus").textContent = text;
        $("pageStatus").hidden = !text;
      }
      function notice(text, entries = null) {
        undo = entries;
        $("noticeText").textContent = text;
        $("undoAction").hidden = !entries;
        $("notice").hidden = false;
        clearTimeout(noticeTimer);
        noticeTimer = setTimeout(() => {
          $("notice").hidden = true;
          undo = null;
        }, 10000);
      }
      let dailyProgress = null,
        noteTimer,
        noteVersion = 0;
      function setTabs() {
        $("savedFilterField").hidden = view !== "later";
        document.querySelectorAll("[data-view]").forEach((b) => {
          const chosen = b.dataset.view === view;
          b.setAttribute("aria-selected", String(chosen));
          b.tabIndex = chosen ? 0 : -1;
        });
        $("pageTitle").textContent =
          view === "today"
            ? "今日待讀"
            : view === "later"
              ? "留給有空的時候"
              : "近期未讀";
        $("intro").textContent =
          view === "today"
            ? "每天一份，最多 8 組。看完就完成，其他內容隨時再看。"
            : view === "later"
              ? "安排本週想讀的內容，記下用途，也整理放久的收藏。"
              : "最近 7 天的未讀內容，依閱讀偏好排序。";
        $("countLabel").textContent = view === "today" ? "篇精選" : "組內容";
        $("includeProjects").parentElement.hidden = view !== "unread";
      }
      function syncUrl() {
        const u = new URL(location.href);
        u.searchParams.set("view", view);
        if (savedFilter !== "all") u.searchParams.set("saved", savedFilter);
        else u.searchParams.delete("saved");
        if (group) u.searchParams.set("group", group);
        else u.searchParams.delete("group");
        if (projects) u.searchParams.set("projects", "1");
        else u.searchParams.delete("projects");
        history.replaceState(null, "", u);
      }
      document.querySelectorAll("[data-view]").forEach(
        (b) =>
          (b.onclick = () => {
            view = b.dataset.view;
            syncUrl();
            setTabs();
            load();
          }),
      );
      document.querySelector(".tabs").addEventListener("keydown", (e) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
        e.preventDefault();
        const buttons = [...document.querySelectorAll("[data-view]")],
          i = buttons.indexOf(document.activeElement);
        const next =
          e.key === "Home"
            ? 0
            : e.key === "End"
              ? 2
              : (i + (e.key === "ArrowRight" ? 1 : -1) + 3) % 3;
        buttons[next].click();
        buttons[next].focus();
      });
      $("interestGroup").onchange = () => {
        group = $("interestGroup").value;
        syncUrl();
        load();
      };
      $("includeProjects").onchange = () => {
        projects = $("includeProjects").checked;
        syncUrl();
        load();
      };
      $("refreshBriefing").onclick = () => load();
      let preferences = {},
        editingInterest = null,
        interestRevision = null,
        interestBusy = false;
