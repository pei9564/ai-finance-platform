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
      function categoryPath(category) {
        const parent = readingCategories.find((item) => item.id === category?.parent_id);
        return parent ? parent.name + " / " + category.name : category?.name || "";
      }
      function categoryOptions(select, entries, previous) {
        select.replaceChildren(...entries.map(([value, label]) => {
          const option = node("option", label);
          option.value = value;
          return option;
        }));
        if ([...select.options].some((option) => option.value === previous)) select.value = previous;
      }
      function syncGroups() {
        const groups = readingCategories.map((category) => [category.id, categoryPath(category)])
          .sort((a, b) => a[1].localeCompare(b[1], "zh-TW"));
        if (!["all", "none", ...groups.map(([id]) => id)].includes(selectedCategory)) selectedCategory = "all";
        categoryOptions($("sourceGroup"), [["", "未分類"], ...groups], $("sourceGroup").value);
      }
      function filterByCategory(id) {
        selectedCategory = id;
        render();
        for (const button of $("categoryTree").querySelectorAll("[data-category-filter]")) {
          button.setAttribute("aria-pressed", String(button.dataset.categoryFilter === id));
        }
      }
      function enableSourceDrag(element, source) {
        element.draggable = true;
        element.addEventListener("dragstart", (event) => {
          draggedSource = source;
          event.dataTransfer.setData("application/x-reading-source", source.id);
          event.dataTransfer.effectAllowed = "move";
        });
        element.addEventListener("dragend", () => {
          draggedSource = null;
          document.querySelectorAll(".drop-target").forEach((target) => target.classList.remove("drop-target"));
        });
      }
      async function moveSource(source, categoryId) {
        if ((source.category_id || null) === categoryId) return;
        try {
          await api("/api/tracking/" + source.id, {
            method: "PATCH",
            body: JSON.stringify({ revision: source.revision, category_id: categoryId }),
          });
          await load();
          toast("已移動「" + source.name + "」。");
        } catch (e) {
          pageMessage(e.message);
          await load();
        }
      }
      function openCategoryEditor(category = null, parentId = null) {
        categoryEdit = { category, parentId };
        $("categoryDialogTitle").textContent = category ? "重新命名分類" : parentId ? "新增子分類" : "新增主分類";
        $("categoryName").value = category?.name || "";
        $("categoryError").hidden = true;
        $("categoryDialog").showModal();
      }
      $("addReadingCategory").onclick = () => openCategoryEditor();
      $("cancelCategory").onclick = () => $("categoryDialog").close();
      $("categoryForm").onsubmit = async (event) => {
        event.preventDefault();
        const { category, parentId } = categoryEdit;
        const name = $("categoryName").value.trim();
        if (!name) {
          $("categoryError").textContent = "請輸入分類名稱。";
          $("categoryError").hidden = false;
          return;
        }
        const save = $("saveCategory");
        save.disabled = true;
        try {
          await api("/api/reading-categories" + (category ? "/" + category.id : ""), {
            method: category ? "PATCH" : "POST",
            body: JSON.stringify(category ? { name } : { name, parent_id: parentId }),
          });
          $("categoryDialog").close();
          await load();
          toast("分類已儲存。");
        } catch (e) {
          $("categoryError").textContent = e.message;
          $("categoryError").hidden = false;
        } finally {
          save.disabled = false;
        }
      };
      async function removeCategory(category) {
        const warning = category.parent_id ? "來源會移到未分類。" : "子分類會一併移除，來源會移到未分類。";
        if (!confirm("刪除「" + category.name + "」？" + warning + "已收集內容會保留。")) return;
        try {
          await api("/api/reading-categories/" + category.id, { method: "DELETE" });
          await load();
          toast("分類已刪除。");
        } catch (e) { pageMessage(e.message); }
      }
      function categoryButton(label, filter, count) {
        const button = node("button", null, "category-name");
        button.dataset.categoryFilter = filter;
        button.setAttribute("aria-label", label + " · " + count);
        button.setAttribute("aria-pressed", String(selectedCategory === filter));
        button.append(node("span", label, "category-label"), node("span", count, "category-count"));
        button.onclick = () => filterByCategory(filter);
        return button;
      }
      document.addEventListener("click", (event) => {
        document.querySelectorAll(".card-menu[open]").forEach((menu) => {
          if (!menu.contains(event.target)) menu.open = false;
        });
      });
      function renderCategories() {
        function row(category) {
          const id = category?.id || null;
          const filter = id || "none";
          const children = new Set(readingCategories.filter((item) => item.parent_id === id).map((item) => item.id));
          const count = sources.filter((source) =>
            (source.category_id || null) === id || (id && children.has(source.category_id))
          ).length;
          const element = node("div", null, "category-row" + (category?.parent_id ? " child" : ""));
          element.dataset.dropCategory = id || "";
          element.append(categoryButton(category?.name || "未分類", filter, count));
          if (category) {
            const menu = node("details", null, "card-menu");
            const summary = node("summary", "⋯");
            summary.setAttribute("aria-label", "分類操作 " + category.name);
            const panel = node("div", null, "menu");
            const rename = node("button", "重新命名");
            rename.setAttribute("aria-label", "重新命名 " + category.name);
            rename.onclick = () => {
              menu.open = false;
              openCategoryEditor(category);
            };
            const remove = node("button", "刪除分類", "remove");
            remove.setAttribute("aria-label", "刪除分類 " + category.name);
            remove.onclick = () => {
              menu.open = false;
              removeCategory(category);
            };
            if (!category.parent_id) {
              const addChild = node("button", "＋ 子分類");
              addChild.onclick = () => {
                menu.open = false;
                openCategoryEditor(null, id);
              };
              panel.append(addChild);
            }
            panel.append(rename, remove);
            menu.append(summary, panel);
            element.append(menu);
          }
          element.ondragover = (event) => {
            if (!draggedSource) return;
            event.preventDefault();
            event.dataTransfer.dropEffect = "move";
            element.classList.add("drop-target");
          };
          element.ondragleave = (event) => {
            if (!element.contains(event.relatedTarget)) element.classList.remove("drop-target");
          };
          element.ondrop = (event) => {
            event.preventDefault();
            element.classList.remove("drop-target");
            if (draggedSource && event.dataTransfer.getData("application/x-reading-source") === draggedSource.id) {
              moveSource(draggedSource, id);
            }
          };
          return element;
        }
        const tree = $("categoryTree");
        tree.replaceChildren(categoryButton("所有分類", "all", sources.length));
        for (const root of readingCategories.filter((category) => !category.parent_id)) {
          const group = node("div", null, "category-group");
          group.append(row(root));
          for (const child of readingCategories.filter((category) => category.parent_id === root.id)) group.append(row(child));
          tree.append(group);
        }
        const unassigned = node("div", null, "category-group");
        unassigned.append(row(null));
        tree.append(unassigned);
      }
      document.querySelectorAll("[data-view]").forEach(
        (b) =>
          (b.onclick = () => {
            currentView = b.dataset.view;
            $("statusFilter").value = "all";
            document
              .querySelectorAll("[data-view]")
              .forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
            render();
          }),
      );
      function render() {
        const query = $("sourceSearch").value.trim().toLocaleLowerCase(),
          kind = $("kindFilter").value,
          status = $("statusFilter").value,
          group = selectedCategory;
        const rows = sources
          .filter(
            (s) =>
              (group === "all" ||
                (group === "none" ? !s.category_id :
                  s.category_id === group || readingCategories.some(
                    (category) => category.id === s.category_id && category.parent_id === group
                  ))) &&
              (currentView === "all" ||
                (currentView === "new"
                  ? s.enabled && (s.content?.unread || 0) > 0
                  : currentView === "issues"
                    ? s.runtime?.status === "error"
                    : !s.enabled)) &&
              (!query ||
                (s.name + " " + s.url).toLocaleLowerCase().includes(query)) &&
              (kind === "all" || s.kind === kind) &&
              (status === "all" || s.enabled === (status === "active")),
          )
          .sort(
            (a, b) =>
              Number(!!b.pinned) - Number(!!a.pinned) ||
              (a.group || "").localeCompare(b.group || "") ||
              a.name.localeCompare(b.name),
          );
        const label = group === "none" ? "未分類" :
          categoryPath(readingCategories.find((category) => category.id === group));
        $("listCaption").textContent =
          (label ? label + " · " : "") + `顯示 ${rows.length} / ${sources.length} 個來源`;
        $("sourceList").replaceChildren();
        if (!rows.length) {
          const box = node("div", null, "empty");
          box.append(
            node(
              "h2",
              sources.length
                ? currentView === "new"
                  ? "目前沒有未讀內容"
                  : currentView === "issues"
                    ? "來源目前沒有收集錯誤"
                    : "沒有符合條件的來源"
                : "開始建立你的追蹤清單",
            ),
            node(
              "p",
              sources.length
                ? "換個關鍵字，或清除篩選看看。"
                : "貼上喜歡的網站或頻道網址，就能集中查看更新。",
              "hint",
            ),
          );
          const button = node(
            "button",
            sources.length ? "清除篩選" : "＋ 新增第一個來源",
            "button primary",
          );
          button.onclick = sources.length
            ? () => {
                $("sourceSearch").value = "";
                $("kindFilter").value = "all";
                $("statusFilter").value = "all";
                selectedCategory = "all";
                renderCategories();
                currentView = "all";
                document
                  .querySelectorAll("[data-view]")
                  .forEach((b) =>
                    b.setAttribute(
                      "aria-pressed",
                      String(b.dataset.view === "all"),
                    ),
                  );
                render();
              }
            : openAdd;
          box.append(button);
          $("sourceList").append(box);
          return;
        }
        rows.forEach((s) => {
          const card = node(
            "article",
            null,
            "source-card" + (s.enabled ? "" : " paused"),
          );
          card.dataset.sourceId = s.id;
          const head = node("div", null, "card-head"),
            icon = node("span", icons[s.kind] || "◎", "source-icon");
          icon.setAttribute("aria-hidden", "true");
          const title = node("h3", s.name, "card-title source-drag");
          title.title = "拖曳到閱讀分類";
          enableSourceDrag(title, s);
          const rt = s.runtime || {};
          const healthLabel = rt.status === "running" ? "正在收集…" :
            rt.status === "error" ? "需要處理" :
            rt.status === "success" ? `上次新增 ${rt.new_count || 0} 篇` : "尚未收集";
          const identity = node("div", null, "source-identity");
          const path = categoryPath(readingCategories.find((c) => c.id === s.category_id));
          const state = s.enabled ? healthLabel : "已暫停";
          const meta = [labels[s.kind], path, state, s.pinned ? "★ 置頂" : ""].filter(Boolean);
          identity.append(title, node("div", meta.join(" · "), "source-meta" +
            (s.enabled && rt.status === "error" ? " problem" : "")));
          head.append(icon, identity);
          const link = node("a", s.url, "source-url");
          link.href = s.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          const tags = node("div", null, "tags");
          [
            labels[s.kind],
            categories[s.source],
            s.lang === "zh" ? "中文" : "英文 / 其他語言",
            ...(s.category_id ? [categoryPath(readingCategories.find((c) => c.id === s.category_id))] : []),
            ...(s.pinned ? ["★ 置頂"] : []),
          ].forEach((t) => tags.append(node("span", t, "tag")));
          const health = node(
              "div",
              null,
              "health" + (s.runtime?.status === "error" ? " problem" : ""),
            );
          health.append(
            node("span", "最後成功：" + timeLabel(rt.last_success_at)),
            node("div", rt.error || ""),
            node(
              "div",
              rt.filtered_count ? `上次篩除 ${rt.filtered_count} 篇` : "",
            ),
            node(
              "div",
              (s.schedule_hours ?? 24)
                ? `${schedulerEnabled ? "自動更新" : "排程未啟用，已儲存頻率"}：每 ${s.schedule_hours ?? 24} 小時`
                : "更新方式：手動",
            ),
          );
          const actions = node("div", null, "source-actions"),
            edit = node("button", "編輯", "button quiet"),
            toggle = node(
              "button",
              s.enabled ? "暫停追蹤" : "恢復追蹤",
              "button",
            );
          edit.onclick = () => openEdit(s);
          toggle.onclick = () => {
            menu.open = false;
            toggleSource(s, card);
          };
          const menu = node("details", null, "card-menu"),
            summary = node("summary", "⋯");
          summary.setAttribute("aria-label", "更多 " + s.name + " 的操作");
          const panel = node("div", null, "menu"),
            check = node("button", "檢查來源"),
            remove = node("button", "移除追蹤", "remove");
          check.onclick = () => checkSource(s, card);
          remove.onclick = () => {
            menu.open = false;
            removeSource = s;
            $("removeName").textContent = s.name;
            $("removeError").hidden = true;
            $("removeDialog").showModal();
            $("cancelRemove").focus();
          };
          const recent = node("div", null, "recent");
          const content = s.content || { events: [], total: 0, unread: 0 };
          recent.append(
            node(
              "span",
              content.total
                ? `${content.total} 篇內容 · ${content.unread} 篇未讀`
                : "還沒有內容，更新來源後會出現在這裡。",
              "hint",
            ),
          );
          content.events.forEach((e) => {
            const a = node("a", e.title);
            a.href = articleUrl(e.uid);
            recent.append(a);
          });
          if (content.total) {
            const all = node("button", "查看全部", "button quiet");
            all.onclick = () => openContent(s);
            recent.append(all);
          }
          const refresh = node("button", "立即更新", "button");
          refresh.disabled = !s.enabled || rt.status === "running";
          refresh.onclick = () => refreshSource(s, refresh);
          const pin = node(
            "button",
            s.pinned ? "★ 已置頂" : "☆ 置頂",
            "button quiet",
          );
          pin.setAttribute("aria-pressed", String(!!s.pinned));
          pin.onclick = async () => {
            cardBusy(card, true);
            try {
              await api("/api/tracking/" + s.id, {
                method: "PATCH",
                body: JSON.stringify({
                  revision: s.revision,
                  pinned: !s.pinned,
                }),
              });
              await load();
            } catch (e) {
              pageMessage(e.message);
              cardBusy(card, false);
            }
          };
          panel.append(toggle, pin, check, remove);
          menu.append(summary, panel);
          actions.append(edit, refresh, menu);
          const row = node("div", null, "source-row");
          row.append(head, actions);
          const details = node("details", null, "source-details");
          details.open = expandedSources.has(s.id);
          details.ontoggle = () => {
            if (details.isConnected) {
              if (details.open) expandedSources.add(s.id);
              else expandedSources.delete(s.id);
            }
          };
          details.append(node("summary", "來源詳情"), link, tags, health, recent);
          card.append(row, details);
          $("sourceList").append(card);
        });
      }
      $("sourceSearch").oninput = render;
      $("kindFilter").onchange = render;
      $("statusFilter").onchange = render;
      function resetForm() {
        $("sourceForm").reset();
        draft = null;
        editing = null;
        stage = "discover";
        dirty = false;
        $("discoverStep").hidden = false;
        $("detailsStep").hidden = true;
        $("candidateList").hidden = true;
        $("backButton").hidden = true;
        $("editUrlField").hidden = true;
        error("");
        setBusy(false);
      }
      function openAdd() {
        resetForm();
        $("dialogTitle").textContent = "你想追蹤什麼？";
        $("dialogStep").textContent = "新增來源 · 1 / 2";
        dialog.showModal();
        $("sourceUrl").focus();
      }
      $("addButton").onclick = openAdd;
      function closeForm() {
        if (busy) return;
        if (dirty && !confirm("尚未儲存變更，要離開嗎？")) return;
        dialog.close();
      }
      $("closeDialog").onclick = closeForm;
      $("cancelButton").onclick = closeForm;
      dialog.addEventListener("cancel", (e) => {
        e.preventDefault();
        closeForm();
      });
      $("sourceForm").addEventListener("input", () => {
        dirty = true;
        error("");
      });
      const examples = {
        web: [
          "例如 https://example.com 或 RSS 網址",
          "網站首頁、RSS / Atom 網址，或想追蹤的單一網頁。",
        ],
        youtube: [
          "例如 https://youtube.com/@channel 或 @名稱",
          "請貼頻道網址，不是單支影片。也可以直接輸入 @名稱。",
        ],
        podcast: [
          "例如 https://example.com/podcast/feed.xml",
          "貼上節目的 RSS 網址。Spotify / Apple Podcast 頁面不一定提供可讀取的 RSS。",
        ],
        github: [
          "例如 https://github.com/owner/repository",
          "追蹤 GitHub 專案的新版本與發布說明。",
        ],
      };
      document.querySelectorAll("[data-example]").forEach(
        (button) =>
          (button.onclick = () => {
            document
              .querySelectorAll("[data-example]")
              .forEach((b) =>
                b.setAttribute("aria-pressed", String(b === button)),
              );
            const v = examples[button.dataset.example];
            $("sourceUrl").placeholder = v[0];
            $("urlHint").textContent = v[1];
            $("sourceUrl").focus();
          }),
      );
      function categoryOf(source) {
        return source === "release" || source === "paper"
          ? "technical"
          : source === "finance" || source.endsWith("_fin")
            ? "finance"
            : "tech";
      }
      function sourceOf(kind, category) {
        if (kind === "github") return "release";
        if (kind === "youtube" || kind === "podcast")
          return kind + "_" + (category === "finance" ? "fin" : "tech");
        return category === "finance" ? "finance" : "news";
      }
      function configureCategories(kind, source) {
        const fixed = kind === "github" || kind === "builtin";
        $("sourceCategory").replaceChildren();
        const options = fixed
          ? [[categoryOf(source), categories[source] || "技術 / 專案"]]
          : [
              ["finance", "財經"],
              ["tech", "科技"],
            ];
        options.forEach(([value, label]) => {
          const option = node("option", label);
          option.value = value;
          $("sourceCategory").append(option);
        });
        $("sourceCategory").value = categoryOf(source || "finance");
      }
      function showDetails(result) {
        draft = result;
        stage = "details";
        $("discoverStep").hidden = true;
        $("detailsStep").hidden = false;
        $("backButton").hidden = !!editing;
        $("dialogTitle").textContent = editing
          ? "編輯追蹤來源"
          : "確認你的追蹤";
        $("dialogStep").textContent = editing ? "來源設定" : "新增來源 · 2 / 2";
        $("sourceNotice").textContent =
          result.message || "修改名稱、分類或語言，下一次蒐集就會使用新設定。";
        $("sourceName").value = result.name || "";
        configureCategories(
          result.kind,
          editing?.source || (result.kind === "github" ? "release" : "finance"),
        );
        $("sourceLanguage").value = editing?.lang || result.lang || "en";
        $("sourceEnabled").checked = editing ? editing.enabled : true;
        $("sourceSchedule").value = String(editing?.schedule_hours ?? 24);
        $("sourceGroup").value = editing ? editing.category_id || "" :
          readingCategories.some((category) => category.id === selectedCategory) ? selectedCategory : "";
        $("sourcePinned").checked = !!editing?.pinned;
        $("includeKeywords").value = (editing?.include_keywords || []).join(
          ", ",
        );
        $("excludeKeywords").value = (editing?.exclude_keywords || []).join(
          ", ",
        );
        $("filterPreview").hidden = true;
        const preview = $("sourcePreview");
        preview.replaceChildren();
        preview.hidden = !(result.preview || []).length;
        if (!preview.hidden) {
          preview.append(
            node(
              "strong",
              result.kind === "webpage" ? "這一頁的文字預覽" : "最近內容預覽",
            ),
          );
          const list = node("ul");
          result.preview.forEach((item) => list.append(node("li", item.title)));
          preview.append(list);
        }
        setBusy(false);
        $("sourceName").focus();
      }
      function openEdit(s) {
        resetForm();
        editing = s;
        draft = { ...s, preview: [] };
        showDetails(draft);
        $("editUrlField").hidden = false;
        $("editUrl").value = s.url;
        $("editUrl").readOnly = s.kind === "builtin";
        dirty = false;
        dialog.showModal();
        $("sourceName").focus();
      }
      $("backButton").onclick = () => {
        draft = null;
        stage = "discover";
        $("discoverStep").hidden = false;
        $("detailsStep").hidden = true;
        $("backButton").hidden = true;
        $("dialogTitle").textContent = "你想追蹤什麼？";
        $("dialogStep").textContent = "新增來源 · 1 / 2";
        $("candidateList").hidden = true;
        error("");
        setBusy(false);
        $("sourceUrl").focus();
      };
      function candidates(result) {
        draft = result;
        const root = $("candidateList");
        root.replaceChildren(node("p", result.message, "hint"));
        result.candidates.forEach((candidate, i) => {
          const label = node("label", null, "feed-choice"),
            radio = node("input");
          radio.type = "radio";
          radio.name = "feedCandidate";
          radio.value = candidate.url;
          radio.checked = i === 0;
          const text = node("span", candidate.name);
          text.append(node("small", candidate.url));
          label.append(radio, text);
          root.append(label);
        });
        root.hidden = false;
        $("saveButton").textContent = "使用這個 RSS";
      }
      $("sourceUrl").addEventListener("input", () => {
        draft = null;
        $("candidateList").hidden = true;
        $("saveButton").textContent = "檢查來源";
      });
      function keywords(id) {
        return [
          ...new Set(
            $(id)
              .value.split(/[,，\n]/)
              .map((s) => s.trim())
              .filter(Boolean),
          ),
        ];
      }
      $("includeKeywords").oninput = $("excludeKeywords").oninput = () => {
        $("filterPreview").hidden = true;
      };
      $("previewFilters").onclick = async () => {
        const include_keywords = keywords("includeKeywords"),
          exclude_keywords = keywords("excludeKeywords");
        if (
          [...include_keywords, ...exclude_keywords].some(
            (k) => k.length > 60,
          ) ||
          include_keywords.length > 12 ||
          exclude_keywords.length > 12
        ) {
          error("每組最多 12 個關鍵字，每個不超過 60 字。");
          return;
        }
        setBusy(true, "preview");
        error("");
        $("filterPreview").hidden = false;
        $("filterPreview").textContent = "正在取得內容並預覽…";
        try {
          const source = editing
            ? null
            : {
                kind: draft.kind,
                url: draft.url,
                name: $("sourceName").value.trim() || draft.name || "預覽來源",
                source: sourceOf(draft.kind, $("sourceCategory").value),
                lang: $("sourceLanguage").value,
              };
          const result = await api("/api/tracking/filter-preview", {
            method: "POST",
            body: JSON.stringify({
              source_id: editing?.id || null,
              source,
              include_keywords,
              exclude_keywords,
            }),
          });
          $("filterPreview").replaceChildren(
            node("strong", `最近 ${result.total} 篇中，保留 ${result.kept} 篇`),
          );
          if (!result.total)
            $("filterPreview").append(
              node("p", "來源目前沒有可預覽的內容。", "hint"),
            );
          const list = node("ul");
          result.items.forEach((e) =>
            list.append(
              node(
                "li",
                (e.kept ? "✓ 保留：" : "× 篩除：") +
                  e.title +
                  (e.reason ? "（" + e.reason + "）" : ""),
              ),
            ),
          );
          $("filterPreview").append(list);
        } catch (e) {
          $("filterPreview").textContent = e.message;
        } finally {
          setBusy(false);
        }
      };
      $("sourceForm").onsubmit = async (event) => {
        event.preventDefault();
        if (busy) return;
        error("");
        if (stage === "discover") {
          const chosen = dialog.querySelector(
            "input[name=feedCandidate]:checked",
          );
          const url =
            chosen && draft?.kind === "choose_feed"
              ? chosen.value
              : $("sourceUrl").value.trim();
          if (!url) {
            error("請先貼上來源網址。");
            $("sourceUrl").focus();
            return;
          }
          setBusy(true);
          try {
            const result = await api("/api/tracking/preview", {
              method: "POST",
              body: JSON.stringify({ url }),
            });
            if (result.kind === "choose_feed") {
              candidates(result);
              setBusy(false);
              $("saveButton").textContent = "使用這個 RSS";
            } else showDetails(result);
          } catch (e) {
            error(e.message);
            setBusy(false);
          }
          return;
        }
        const name = $("sourceName").value.trim();
        if (!name) {
          error("請填寫容易辨認的來源名稱。");
          $("sourceName").focus();
          return;
        }
        const source =
          editing?.kind === "builtin"
            ? editing.source
            : sourceOf(draft.kind, $("sourceCategory").value);
        const payload = {
          name,
          source,
          lang: $("sourceLanguage").value,
          enabled: $("sourceEnabled").checked,
          schedule_hours: Number($("sourceSchedule").value),
          category_id: $("sourceGroup").value || null,
          pinned: $("sourcePinned").checked,
          include_keywords: keywords("includeKeywords"),
          exclude_keywords: keywords("excludeKeywords"),
        };
        if (
          payload.include_keywords.length > 12 ||
          payload.exclude_keywords.length > 12 ||
          [...payload.include_keywords, ...payload.exclude_keywords].some(
            (k) => k.length > 60,
          )
        ) {
          error("每組最多 12 個關鍵字，每個不超過 60 字。");
          return;
        }
        setBusy(true);
        try {
          if (editing && !$("editUrl").readOnly && $("editUrl").value.trim() !== editing.url) {
            const url = $("editUrl").value.trim();
            if (!url) throw Error("請填寫來源網址。");
            const result = await api("/api/tracking/preview", {
              method: "POST", body: JSON.stringify({ url }),
            });
            if (result.kind !== editing.kind) throw Error("請提供同類型的直接網址，例如 RSS 或 YouTube 頻道。");
            payload.url = result.url;
          }
          const saved = await api(
            editing ? "/api/tracking/" + editing.id : "/api/tracking",
            {
              method: editing ? "PATCH" : "POST",
              body: JSON.stringify(
                editing
                  ? { ...payload, revision: editing.revision }
                  : { ...payload, kind: draft.kind, url: draft.url },
              ),
            },
          );
          const wasEditing = !!editing;
          dirty = false;
          dialog.close();
          await load();
          toast(wasEditing ? "追蹤設定已儲存。" : "已加入追蹤。");
          if (!wasEditing) {
            pageMessage("已加入「" + saved.name + "」，現在就收集第一批內容。");
            const first = node("button", "收集這個來源", "button primary");
            first.onclick = () => refreshSource(saved, first);
            $("pageStatus").append(first);
          }
        } catch (e) {
          error(e.message);
        } finally {
          setBusy(false);
        }
      };
      function cardBusy(card, value) {
        card.querySelectorAll("button").forEach((b) => (b.disabled = value));
      }
      async function toggleSource(s, card) {
        cardBusy(card, true);
        try {
          await api("/api/tracking/" + s.id, {
            method: "PATCH",
            body: JSON.stringify({ revision: s.revision, enabled: !s.enabled }),
          });
          await load();
          toast(
            s.enabled
              ? "已暫停，已保存的內容仍會保留。"
              : "已恢復追蹤，下一次蒐集會收集新內容。",
          );
        } catch (e) {
          pageMessage(e.message);
          cardBusy(card, false);
        }
      }
      async function checkSource(s, card) {
        cardBusy(card, true);
        card.querySelector(".card-menu").open = false;
        pageMessage("正在檢查「" + s.name + "」…");
        try {
          const result = await api("/api/tracking/" + s.id + "/check", {
            method: "POST",
          });
          pageMessage("「" + s.name + "」：" + result.message);
        } catch (e) {
          pageMessage("「" + s.name + "」：" + e.message);
        } finally {
          cardBusy(card, false);
        }
      }
      $("cancelRemove").onclick = () => $("removeDialog").close();
      $("confirmRemove").onclick = async () => {
        if (!removeSource) return;
        $("confirmRemove").disabled = true;
        $("cancelRemove").disabled = true;
        try {
          await api(
            "/api/tracking/" +
              removeSource.id +
              "?revision=" +
              removeSource.revision,
            { method: "DELETE" },
          );
          $("removeDialog").close();
          await load();
          toast("已移除追蹤，已保存的內容仍然保留。");
        } catch (e) {
          $("removeError").textContent = e.message;
          $("removeError").hidden = false;
        } finally {
          $("confirmRemove").disabled = false;
          $("cancelRemove").disabled = false;
        }
      };
      let wasCollecting = false;
      async function refreshSource(s, button) {
        button.disabled = true;
        try {
          await api("/api/tracking/" + s.id + "/collect", { method: "POST" });
          pageMessage("正在更新「" + s.name + "」，完成後會顯示最新內容。");
          wasCollecting = true;
          await collectionStatus();
        } catch (e) {
          pageMessage(e.message);
        } finally {
          button.disabled = false;
        }
      }
      async function collectionStatus() {
        try {
          const d = await api("/api/status");
          $("collectButton").disabled = !!d.running;
          if (d.running) pageMessage("正在蒐集內容，你可以繼續整理追蹤清單。");
          else if (wasCollecting)
            pageMessage("蒐集已結束，請回閱讀工作台查看內容與執行結果。");
          if (wasCollecting || d.running) await load();
          wasCollecting = !!d.running;
        } catch {}
      }
      $("collectButton").onclick = async () => {
        $("collectButton").disabled = true;
        try {
          await api("/api/run", { method: "POST" });
          pageMessage("已開始蒐集，完成後可回閱讀工作台查看新內容。");
        } catch (e) {
          pageMessage(e.message);
          $("collectButton").disabled = false;
        }
      };
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape")
          document
            .querySelectorAll(".card-menu[open]")
            .forEach((m) => (m.open = false));
      });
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
      let contentSource = null,
        contentOffset = 0,
        contentVersion = 0;
      $("closeContent").onclick = () => {
        $("contentDialog").close();
        contentVersion++;
      };
      $("contentDialog").addEventListener("cancel", () => contentVersion++);
      async function openContent(s) {
        contentSource = s;
        contentOffset = 0;
        contentVersion++;
        $("contentTitle").textContent = s.name;
        $("contentList").replaceChildren();
        $("contentDialog").showModal();
        await loadContent();
      }
      async function loadContent() {
        const version = contentVersion;
        $("contentStatus").textContent = "正在載入…";
        $("moreContent").disabled = true;
        try {
          const data = await api(
            "/api/tracking/" +
              contentSource.id +
              "/content?offset=" +
              contentOffset,
          );
          if (version !== contentVersion) return;
          data.events.forEach((e) => {
            const a = node("a", e.title);
            a.href = articleUrl(e.uid);
            a.append(node("small", timeLabel(e.created_at)));
            $("contentList").append(a);
          });
          contentOffset += data.events.length;
          $("contentStatus").textContent = data.total
            ? `已顯示 ${contentOffset} / ${data.total} 篇`
            : "還沒有收集到內容。";
          $("moreContent").hidden = contentOffset >= data.total;
          $("moreContent").textContent = "載入更多";
        } catch (e) {
          if (version !== contentVersion) return;
          $("contentStatus").textContent = e.message;
          $("moreContent").hidden = false;
          $("moreContent").textContent = "重試";
        } finally {
          if (version === contentVersion) $("moreContent").disabled = false;
        }
      }
      $("moreContent").onclick = loadContent;
      load();
      collectionStatus();
      setInterval(collectionStatus, 10000);
