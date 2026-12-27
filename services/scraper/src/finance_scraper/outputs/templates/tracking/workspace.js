      const $ = (id) => document.getElementById(id),
        dialog = $("sourceDialog");
      const labels = {
          rss: "網站 RSS",
          youtube: "YouTube",
          podcast: "Podcast",
          webpage: "單一網頁",
          github: "GitHub",
          builtin: "內建來源",
        },
        icons = {
          rss: "▤",
          youtube: "▶",
          podcast: "♫",
          webpage: "▧",
          github: "⌘",
          builtin: "◎",
        };
      const categories = {
        news: "科技",
        finance: "財經",
        youtube_tech: "科技",
        youtube_fin: "財經",
        podcast_tech: "科技",
        podcast_fin: "財經",
        release: "技術 / 專案",
        paper: "研究論文",
      };
      let currentView = "all";
      let selectedCategory = "all";
      const expandedSources = new Set();
      if (matchMedia("(max-width: 850px)").matches) $("categoryBoard").open = false;
      let readingCategories = [],
        draggedSource = null,
        categoryEdit = null,
        schedulerEnabled = false,
        sources = [],
        draft = null,
        editing = null,
        stage = "discover",
        dirty = false,
        busy = false,
        removeSource = null,
        toastTimer,
        queryVersion = 0;
      function node(tag, text, className) {
        const n = document.createElement(tag);
        if (text != null) n.textContent = text;
        if (className) n.className = className;
        return n;
      }
      async function api(path, options = {}) {
        let r;
        try {
          r = await fetch(path, {
            ...options,
            headers: {
              "Content-Type": "application/json",
              ...(options.headers || {}),
            },
          });
        } catch {
          throw Error("連線中斷，請確認服務後再試一次。");
        }
        const d = await r.json().catch(() => ({}));
        if (!r.ok) {
          const message =
            typeof d.detail === "string"
              ? d.detail
              : r.status === 422
                ? "欄位內容不正確，請檢查名稱與網址。"
                : "操作失敗，請稍後再試。";
          throw Error(message);
        }
        return d;
      }
      function toast(message) {
        $("toast").textContent = message;
        $("toast").hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => ($("toast").hidden = true), 4500);
      }
      function pageMessage(text) {
        $("pageStatus").textContent = text;
        $("pageStatus").hidden = !text;
      }
      function error(text) {
        $("formError").textContent = text;
        $("formError").hidden = !text;
      }
      function setBusy(value, activity = "") {
        busy = value;
        dialog
          .querySelectorAll("button,input,select")
          .forEach((n) => (n.disabled = value));
        $("saveButton").textContent =
          value && activity === "preview"
            ? "預覽中…"
            : value
              ? stage === "discover"
                ? "正在檢查…"
                : "正在儲存…"
              : stage === "discover"
                ? "檢查網址"
                : editing
                  ? "儲存修改"
                  : "加入追蹤";
      }
      async function load() {
        const version = ++queryVersion;
        $("sourceList").setAttribute("aria-busy", "true");
        try {
          const [data, taxonomy] = await Promise.all([
            api("/api/tracking"), api("/api/reading-categories"),
          ]);
          if (version !== queryVersion) return;
          sources = data.sources;
          schedulerEnabled = data.scheduler_enabled;
          if (!schedulerEnabled) $("sourceSchedule").nextElementSibling.textContent = "更新頻率會儲存，主機未啟用排程時請用「立即更新」收集文章。";
          readingCategories = taxonomy.categories;
          syncGroups();
          renderCategories();
          render();
        } catch (e) {
          if (version !== queryVersion) return;
          const empty = node("div", null, "empty");
          empty.append(
            node("h2", "無法載入追蹤清單"),
            node("p", e.message, "hint"),
          );
          const retry = node("button", "重新載入", "button");
          retry.onclick = load;
          empty.append(retry);
          $("sourceList").replaceChildren(empty);
          $("listCaption").textContent = "";
        } finally {
          if (version === queryVersion)
            $("sourceList").setAttribute("aria-busy", "false");
        }
      }
      function timeLabel(value) {
        return value
          ? new Date(value).toLocaleString("zh-TW", {
              month: "numeric",
              day: "numeric",
              hour: "2-digit",
              minute: "2-digit",
            })
          : "尚未成功收集";
      }
