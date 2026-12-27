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
