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
      function showPreferences(data) {
        preferences = data;
        $("interestCards").replaceChildren();
        if (!data.interests?.length)
          $("interestCards").append(
            el("p", "還沒設定，可以從下方範例開始。", "note"),
          );
        for (const entry of data.interests || []) {
          const box = el("div", null, "interest-card");
          const edit = el("button", entry.name, "text-button");
          edit.onclick = () => openInterest(entry);
          const remove = el("button", "移除", "text-button");
          remove.setAttribute("aria-label", "移除興趣 " + entry.name);
          remove.onclick = async () => {
            if (!confirm(`移除「${entry.name}」？已產生的今日清單不會改變。`))
              return;
            remove.disabled = true;
            try {
              await api(
                `/api/briefing/interests/${entry.id}?revision=${preferences.revision}`,
                { method: "DELETE" },
              );
              await load();
            } catch (e) {
              status(e.message);
              remove.disabled = false;
            }
          };
          box.append(edit, el("p", entry.keywords.join(" · "), "note"), remove);
          $("interestCards").append(box);
        }
        $("topicChips").replaceChildren();
        if (!data.topics?.length)
          $("topicChips").append(el("span", "還沒有關注主題", "note"));
        for (const topic of data.topics || []) {
          const b = el("button", topic + " ×", "chip");
          b.setAttribute("aria-label", "取消關注 " + topic);
          b.onclick = () => openFeedback(null, "unfollow", topic);
          $("topicChips").append(b);
        }
        $("mutedChips").replaceChildren();
        $("mutedSection").hidden = !(data.muted_topics || []).length;
        for (const topic of data.muted_topics || []) {
          const b = el("button", topic + " ×", "chip");
          b.setAttribute("aria-label", "恢復 " + topic + " 的排序");
          b.onclick = () => openFeedback(null, "unmute", topic);
          $("mutedChips").append(b);
        }
      }
      function resetInterestPreview() {
        interestRevision = null;
        $("saveInterest").disabled = true;
        $("interestPreview").hidden = true;
      }
      function interestBody() {
        return {
          id: editingInterest?.id || null,
          name: $("interestName").value.trim(),
          keywords: $("interestKeywords")
            .value.split(/[,，\n]/)
            .map((x) => x.trim())
            .filter(Boolean),
        };
      }
      function openInterest(entry = null) {
        editingInterest = entry;
        $("interestName").value = entry?.name || "";
        $("interestKeywords").value = (entry?.keywords || []).join(", ");
        $("interestError").hidden = true;
        resetInterestPreview();
        $("interestDialog").showModal();
        $("interestName").focus();
      }
      $("addInterest").onclick = () => openInterest();
      $("closeInterest").onclick = () => {
        if (!interestBusy) $("interestDialog").close();
      };
      $("interestDialog").addEventListener("cancel", (e) => {
        if (interestBusy) e.preventDefault();
      });
      for (const [name, words] of [
        ["兩台電腦跑 k3s", ["k3s", "Kubernetes", "Tailscale"]],
        [
          "本機語音轉文字",
          ["Whisper", "語音辨識", "speech recognition", "transcription"],
        ],
        ["台灣半導體動態", ["台積電", "TSMC", "半導體", "semiconductor"]],
      ]) {
        const b = el("button", name, "chip");
        b.type = "button";
        b.onclick = () => {
          $("interestName").value = name;
          $("interestKeywords").value = words.join(", ");
          resetInterestPreview();
        };
        $("interestPresets").append(b);
      }
      $("interestName").oninput = resetInterestPreview;
      $("interestKeywords").oninput = resetInterestPreview;
      function setInterestBusy(busy) {
        interestBusy = busy;
        $("interestForm")
          .querySelectorAll("button,input")
          .forEach((b) => (b.disabled = busy));
        $("saveInterest").disabled = busy || !interestRevision;
      }
      $("previewInterest").onclick = async () => {
        if (!$("interestForm").reportValidity()) return;
        resetInterestPreview();
        setInterestBusy(true);
        $("interestError").hidden = true;
        try {
          const data = await api("/api/briefing/interests/preview", {
            method: "POST",
            body: JSON.stringify(interestBody()),
          });
          interestRevision = data.revision;
          $("interestPreview").replaceChildren(
            el(
              "p",
              `近期未讀有 ${data.matched_count} 篇符合${data.limited ? "（以最近 1,500 篇估計）" : ""}。`,
            ),
          );
          data.examples.forEach((e) =>
            $("interestPreview").append(el("p", e.title)),
          );
          $("interestPreview").hidden = false;
        } catch (e) {
          $("interestError").textContent = e.message;
          $("interestError").hidden = false;
        } finally {
          setInterestBusy(false);
        }
      };
      $("interestForm").onsubmit = async (e) => {
        e.preventDefault();
        if (!interestRevision || interestBusy) return;
        setInterestBusy(true);
        try {
          await api("/api/briefing/interests", {
            method: "POST",
            body: JSON.stringify({
              ...interestBody(),
              revision: interestRevision,
            }),
          });
          $("interestDialog").close();
          notice("具體興趣已儲存，新的精選將依此挑選。");
          await load();
        } catch (e) {
          resetInterestPreview();
          $("interestError").textContent = e.message;
          $("interestError").hidden = false;
        } finally {
          setInterestBusy(false);
        }
      };
      async function load(more = false) {
        const epoch = ++version;
        clearTimeout(noteTimer);
        noteVersion++;
        loading = true;
        $("articleList").setAttribute("aria-busy", "true");
        $("loadMore").disabled = true;
        if (!more) {
          offset = 0;
          items = [];
          $("articleList").replaceChildren(
            el("p", "正在整理待讀內容…", "loading"),
          );
        }
        try {
          const query = new URLSearchParams({
            view,
            group,
            projects: String(projects),
            offset: String(offset),
            saved_filter: savedFilter,
          });
          const data = await api("/api/briefing?" + query);
          if (epoch !== version) return;
          items.push(...data.items);
          offset = items.length;
          dailyProgress = data.progress;
          currentWeek = data.week_of;
          $("dailyProgress").hidden = !dailyProgress;
          if (dailyProgress)
            $("dailyProgress").textContent =
              `${dailyProgress.day} 固定清單 · 已讀 ${dailyProgress.read}／${dailyProgress.total} · 稍後 ${dailyProgress.later} · 略過 ${dailyProgress.skipped} · 已處理 ${dailyProgress.done}／${dailyProgress.total}`;
          $("pickCount").textContent = dailyProgress
            ? `${dailyProgress.done}／${dailyProgress.total}`
            : data.total;
          $("countLabel").textContent = dailyProgress ? "今日已處理" : "組內容";
          $("listHint").textContent =
            (view === "today"
              ? "相近報導已合併，每張卡片都有入選原因。"
              : `顯示 ${items.length} / ${data.total} 組內容。`) +
            (data.limited ? " 近期內容較多，完整清單可至閱讀工作台查看。" : "");
          $("loadMore").hidden = offset >= data.total;
          const selected = group;
          $("interestGroup").replaceChildren();
          for (const [value, label] of [
            ["", "全部興趣"],
            ...data.groups.map((g) => [g, g]),
          ]) {
            const o = el("option", label);
            o.value = value;
            $("interestGroup").append(o);
          }
          if (selected && !data.groups.includes(selected)) {
            const o = el("option", selected);
            o.value = selected;
            $("interestGroup").append(o);
          }
          $("interestGroup").value = selected;
          showPreferences(data.preferences);
          $("healthHint").textContent = data.needs_attention
            ? `${data.needs_attention} 個來源需要處理，可至來源管理查看。`
            : "";
          render();
          if (view === "today" && items.length) refreshNotes(true);
        } catch (e) {
          if (epoch !== version) return;
          const box = el("div", null, "empty");
          box.append(el("h2", "暫時無法載入待讀清單"), el("p", e.message));
          const retry = el("button", "重新載入", "button");
          retry.onclick = () => load();
          box.append(retry);
          $("articleList").replaceChildren(box);
          $("loadMore").hidden = true;
          $("listHint").textContent = "";
          $("pickCount").textContent = "—";
        } finally {
          if (epoch === version) {
            loading = false;
            $("articleList").setAttribute("aria-busy", "false");
            $("loadMore").disabled = false;
          }
        }
      }
      $("loadMore").onclick = () => {
        if (!loading) load(true);
      };
      function render() {
        const root = $("articleList");
        root.replaceChildren();
        if (!items.length) {
          const box = el("div", null, "empty");
          box.append(
            el(
              "h2",
              dailyProgress?.complete
                ? "今天完成了"
                : view === "later"
                  ? "還沒有稍後閱讀的內容"
                  : "目前沒有待讀內容",
            ),
            el(
              "p",
              dailyProgress?.complete
                ? "今天的清單已處理完畢，明天再來。想繼續讀，可切換近期未讀或稍後閱讀。"
                : group
                  ? "換個興趣分組看看。"
                  : view === "today"
                    ? "今天沒有符合條件的新內容。可以更新置頂來源、調整具體興趣，或到近期未讀看看其他內容。"
                    : "看到想讀的文章，按「稍後看」就能保存在這裡。",
            ),
          );
          const a = el("div", null, "actions");
          if (group) {
            const clear = el("button", "查看全部興趣", "button");
            clear.onclick = () => {
              group = "";
              syncUrl();
              load();
            };
            a.append(clear);
          }
          const manage = el("a", "管理追蹤來源", "button");
          manage.href = "/tracking/sources";
          a.append(manage);
          box.append(a);
          root.append(box);
          return;
        }
        items.forEach((item, index) => {
          const card = el("article", null, "article");
          card.dataset.uid = item.uid;
          const meta = el("div", null, "article-top");
          meta.append(
            el("span", String(index + 1).padStart(2, "0"), "order"),
            el("span", item.feed_name),
            el(
              "span",
              new Date(item.created_at).toLocaleDateString("zh-TW", {
                month: "numeric",
                day: "numeric",
              }),
            ),
          );
          const title = el("h2"),
            link = el("a", item.title);
          link.href = articleUrl(item.uid);
          title.append(link);
          const reasons = el("div");
          item.reasons.forEach((r) => reasons.append(el("span", r, "reason")));
          const excerpt = el("div", null, "excerpt");
          excerpt.append(
            el("p", item.excerpt_label, "excerpt-label"),
            el("p", item.excerpt),
          );
          const note = el("div", null, "chinese-note");
          note.dataset.noteUid = item.uid;
          if (item.reading_note?.status === "ready")
            paintReadyNote(note, item.reading_note);
          const actions = el("div", null, "actions");
          for (const [action, label, cls] of [
            ["read", "閱讀", "button primary"],
            ["later", item.later ? "已存稍後" : "稍後看", "button"],
            ["skip", "略過", "button quiet"],
          ]) {
            const b = el("button", label, cls);
            b.disabled = action === "later" && item.later;
            b.onclick = () => act(item, action, card);
            actions.append(b);
          }
          const feedback = el("div", null, "feedback-actions");
          for (const [action, label] of [
            ["follow", "追蹤這個主題"],
            ["less", "這類少一點"],
          ]) {
            const b = el("button", label, "text-button");
            b.onclick = () => openFeedback(item, action);
            feedback.append(b);
          }
          const reports = el("details", null, "reports");
          reports.append(
            el(
              "summary",
              item.reports.length > 1
                ? `展開 ${item.reports.length} 篇相近報導`
                : "查看原始報導",
            ),
          );
          for (const report of item.reports) {
            const a = el("a", report.feed_name + " · " + report.title);
            try {
              const u = new URL(report.url);
              if (["http:", "https:"].includes(u.protocol)) {
                a.href = u.href;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
              }
            } catch {}
            reports.append(a);
          }
          const plans = el("div", null, "reading-plans");
          for (const [i, plan] of (item.plans || []).entries()) {
            const row = el("div", null, "reading-plan");
            if (plan.note)
              row.append(el("p", "我的筆記：" + plan.note, "personal-note"));
            if (plan.week_of)
              row.append(
                el(
                  "p",
                  plan.week_of === currentWeek
                    ? plan.read
                      ? "本週計畫 · 已讀"
                      : "本週想讀"
                    : `先前計畫 · ${plan.week_of} 那週`,
                  "note",
                ),
              );
            if (i > 0 && !plan.note && !plan.week_of && view !== "later")
              continue;
            if (item.plans.length > 1 && view === "later")
              row.append(el("p", `同題收藏 ${i + 1}：${plan.title}`, "note"));
            const controls = el("div", null, "actions");
            const edit = el(
              "button",
              plan.note ? "編輯筆記" : "寫筆記",
              "text-button",
            );
            edit.onclick = () => openPlan(plan);
            controls.append(edit);
            const weekly = el(
              "button",
              plan.week_of === currentWeek ? "移出本週" : "本週想讀",
              "text-button",
            );
            weekly.onclick = () =>
              changePlan(
                plan,
                { this_week: plan.week_of !== currentWeek },
                weekly,
              );
            controls.append(weekly);
            if (view === "later") {
              const keep = el("button", "繼續保留", "text-button");
              keep.onclick = () => changePlan(plan, { action: "keep" }, keep);
              controls.append(keep);
              if (plan.later || plan.week_of) {
                const remove = el("button", "取消稍後", "text-button");
                remove.onclick = () =>
                  changePlan(plan, { action: "remove" }, remove);
                controls.append(remove);
              }
            }
            row.append(controls);
            plans.append(row);
          }
          card.append(
            meta,
            title,
            reasons,
            excerpt,
            note,
            actions,
            feedback,
            reports,
            plans,
          );
          root.append(card);
        });
      }
      let editingPlan = null,
        planBusy = false;
      function openPlan(plan) {
        editingPlan = plan;
        $("planArticle").textContent = plan.title;
        $("planNote").value = plan.note || "";
        $("planWeek").checked = plan.week_of === currentWeek;
        $("planError").hidden = true;
        $("planDialog").showModal();
        $("planNote").focus();
      }
      $("closePlan").onclick = () => {
        if (!planBusy) $("planDialog").close();
      };
      $("planDialog").addEventListener("cancel", (e) => {
        if (planBusy) e.preventDefault();
      });
      async function changePlan(plan, changes, button) {
        button.disabled = true;
        try {
          await api(
            `/api/briefing/reading-plan/${encodeURIComponent(plan.uid)}`,
            {
              method: "PATCH",
              body: JSON.stringify({
                revision: plan.plan_revision || 0,
                ...changes,
              }),
            },
          );
          notice(
            changes.action === "remove"
              ? "已取消稍後與本週計畫，筆記仍保留。"
              : changes.action === "keep"
                ? "已保留，兩週後再提醒整理。"
                : "閱讀計畫已更新。",
          );
          await load();
        } catch (e) {
          status(e.message);
        } finally {
          button.disabled = false;
        }
      }
      $("planForm").onsubmit = async (e) => {
        e.preventDefault();
        if (planBusy) return;
        planBusy = true;
        $("planForm")
          .querySelectorAll("input,textarea,button")
          .forEach((b) => (b.disabled = true));
        try {
          await api(
            `/api/briefing/reading-plan/${encodeURIComponent(editingPlan.uid)}`,
            {
              method: "PATCH",
              body: JSON.stringify({
                revision: editingPlan.plan_revision || 0,
                note: $("planNote").value,
                this_week: $("planWeek").checked,
              }),
            },
          );
          $("planDialog").close();
          notice("筆記與閱讀計畫已儲存。");
          await load();
        } catch (e) {
          $("planError").textContent = e.message;
          $("planError").hidden = false;
        } finally {
          planBusy = false;
          $("planForm")
            .querySelectorAll("input,textarea,button")
            .forEach((b) => (b.disabled = false));
        }
      };
      function readingPoint(label, text, limit) {
        if (text.length <= limit) return el("p", label + text);
        const details = el("details");
        details.append(
          el("summary", label + text.slice(0, limit) + "…（展開）"),
          el("p", text),
        );
        return details;
      }
      function paintReadyNote(box, n) {
        box.append(
          el("p", "中文閱讀重點 · AI 整理", "excerpt-label"),
          readingPoint("發生什麼事：", n.data.what, 120),
          readingPoint("值得深入看：", n.data.detail, 180),
        );
        const cited = el("details");
        cited.append(
          el("summary", "查看依據與來源"),
          el("blockquote", n.data.quote),
        );
        if (n.data.citation_note)
          cited.append(el("p", n.data.citation_note, "note"));
        const item = items.find((i) => i.uid === box.dataset.noteUid);
        const a = el("a", "閱讀來源全文");
        a.href = articleUrl(item.uid);
        cited.append(a);
        box.append(cited);
      }
      async function refreshNotes(start = false, retryUid = null) {
        const request = ++noteVersion;
        try {
          const data = await api(
            "/api/briefing/summaries",
            start || retryUid
              ? {
                  method: "POST",
                  body: JSON.stringify({ retry_uid: retryUid }),
                }
              : {},
          );
          if (request !== noteVersion || view !== "today") return;
          let pending = false;
          document.querySelectorAll("[data-note-uid]").forEach((box) => {
            const n = data.notes[box.dataset.noteUid];
            box.replaceChildren();
            if (!n) return;
            if (n.status === "ready") {
              paintReadyNote(box, n);
            } else if (n.status === "queued" || n.status === "running") {
              pending = true;
              box.append(
                el("p", "正在整理中文重點，你可以先閱讀原文摘錄。", "note"),
              );
            } else if (n.status === "insufficient")
              box.append(
                el(
                  "p",
                  "來源內容不足，先保留摘錄，避免產生不完整重點。",
                  "note",
                ),
              );
            else if (n.status === "error") {
              box.append(el("p", n.error, "note"));
              if (n.can_retry) {
                const b = el("button", "重試中文重點", "button quiet");
                b.onclick = () => {
                  b.disabled = true;
                  refreshNotes(false, box.dataset.noteUid);
                };
                box.append(b);
              } else if (n.retry_after) {
                box.append(
                  el(
                    "p",
                    `本輪已嘗試 3 次；${new Date(n.retry_after).toLocaleString("zh-TW", { timeZone: "Asia/Taipei" })}（台北時間）後可再手動重試。`,
                    "note",
                  ),
                );
              }
            }
          });
          if (pending) noteTimer = setTimeout(() => refreshNotes(), 2500);
        } catch (e) {
          if (request !== noteVersion) return;
          document.querySelectorAll("[data-note-uid]").forEach((box) => {
            box.replaceChildren(
              el("p", "中文重點連線中斷，可重新整理重試。", "note"),
            );
          });
        }
      }
      async function act(item, action, card) {
        card.querySelectorAll("button").forEach((b) => (b.disabled = true));
        try {
          const result = await api("/api/briefing/state", {
            method: "POST",
            body: JSON.stringify({ action, uids: item.uids }),
          });
          if (action === "read") {
            location.href = articleUrl(item.uid);
            return;
          }
          notice(
            action === "later"
              ? "已留到稍後閱讀。"
              : "已略過這組內容，可在閱讀工作台的隱藏內容找到。",
            result.undo,
          );
          await load();
        } catch (e) {
          status(e.message);
          render();
        }
      }
      $("undoAction").onclick = async () => {
        if (!undo) return;
        const entries = undo;
        $("undoAction").disabled = true;
        try {
          await api("/api/briefing/undo", {
            method: "POST",
            body: JSON.stringify({ entries }),
          });
          notice("已復原。");
          await load();
        } catch (e) {
          status(e.message);
        } finally {
          $("undoAction").disabled = false;
        }
      };
      function resetPreview() {
        feedbackSnapshot = null;
        $("feedbackPreview").hidden = true;
        $("confirmFeedback").disabled = true;
        $("feedbackError").hidden = true;
        $("sourceField").hidden = $("feedbackAction").value !== "exclude";
      }
      function openFeedback(item, action, keyword = "") {
        $("feedbackForm").reset();
        $("feedbackAction").value = action;
        $("feedbackSource").replaceChildren();
        for (const source of item?.sources || []) {
          const o = el("option", source.name);
          o.value = source.id;
          $("feedbackSource").append(o);
        }
        $("feedbackAction").querySelector('[value="exclude"]').disabled =
          !item?.sources?.length;
        const text = (item?.title + " " + item?.excerpt).toLowerCase();
        const suggestions = [
          "AI",
          "台積電",
          "半導體",
          "LLM",
          "Python",
          "GPU",
          "利率",
          "資安",
          "機器人",
          "NVIDIA",
        ].filter((t) => text.includes(t.toLowerCase()));
        $("keywordSuggestions").replaceChildren();
        suggestions.forEach((t) => {
          const b = el("button", t, "chip");
          b.type = "button";
          b.onclick = () => {
            $("feedbackKeyword").value = t;
            resetPreview();
          };
          $("keywordSuggestions").append(b);
        });
        $("feedbackKeyword").value = keyword || suggestions[0] || "";
        resetPreview();
        $("feedbackDialog").showModal();
        $("feedbackKeyword").focus();
      }
      function closeFeedback() {
        if (!feedbackBusy) $("feedbackDialog").close();
      }
      $("closeFeedback").onclick = $("cancelFeedback").onclick = closeFeedback;
      $("feedbackDialog").addEventListener("cancel", (e) => {
        if (feedbackBusy) e.preventDefault();
      });
      $("feedbackForm").addEventListener("input", resetPreview);
      $("feedbackAction").onchange = resetPreview;
      $("feedbackSource").onchange = resetPreview;
      $("addTopic").onclick = () => openFeedback(null, "follow");
      function feedbackError(message) {
        $("feedbackError").textContent = message;
        $("feedbackError").hidden = false;
      }
      function feedbackLoading(value) {
        feedbackBusy = value;
        $("feedbackForm")
          .querySelectorAll("button,input,select")
          .forEach((n) => (n.disabled = value));
        $("confirmFeedback").disabled = value || !feedbackSnapshot;
      }
      $("previewFeedback").onclick = async () => {
        const keyword = $("feedbackKeyword").value.trim();
        if (!keyword) {
          feedbackError("請先輸入想調整的主題或關鍵字。");
          return;
        }
        const body = {
          action: $("feedbackAction").value,
          keyword,
          source_id:
            $("feedbackAction").value === "exclude"
              ? $("feedbackSource").value
              : null,
        };
        resetPreview();
        feedbackLoading(true);
        try {
          const result = await api("/api/briefing/feedback/preview", {
            method: "POST",
            body: JSON.stringify(body),
          });
          feedbackSnapshot = { ...body, revision: result.revision };
          const preview = $("feedbackPreview");
          preview.replaceChildren(
            el("strong", result.description),
            el(
              "p",
              `目前近期未讀中有 ${result.matched_count} 篇符合，以下是範例：`,
            ),
          );
          if (!result.matched_count)
            preview.append(
              el("p", "目前沒有符合的文章，設定仍可用於之後的內容。"),
            );
          const list = el("ul");
          result.examples.forEach((e) => list.append(el("li", e.title)));
          preview.append(list);
          preview.hidden = false;
        } catch (e) {
          feedbackError(e.message);
        } finally {
          feedbackLoading(false);
        }
      };
      $("feedbackForm").onsubmit = async (e) => {
        e.preventDefault();
        if (!feedbackSnapshot || feedbackBusy) return;
        feedbackLoading(true);
        try {
          await api("/api/briefing/feedback", {
            method: "POST",
            body: JSON.stringify(feedbackSnapshot),
          });
          $("feedbackDialog").close();
          notice("已套用你確認的偏好。");
          await load();
        } catch (e) {
          feedbackSnapshot = null;
          feedbackError(e.message);
        } finally {
          feedbackLoading(false);
        }
      };
      $("collectPinned").onclick = async () => {
        $("collectPinned").disabled = true;
        try {
          await api("/api/briefing/refresh", { method: "POST" });
          wasCollecting = true;
          status("正在背景更新置頂來源，你可以先閱讀現有內容。");
        } catch (e) {
          status(e.message);
          $("collectPinned").disabled = false;
        }
      };
      async function pollCollection() {
        try {
          const state = await api("/api/status");
          $("collectPinned").disabled = !!state.running;
          if (wasCollecting && !state.running) {
            status(
              state.error
                ? "這次更新未完成，請至來源管理查看狀態。"
                : "更新已結束，清單已重新整理。",
            );
            await load();
          }
          wasCollecting = !!state.running;
        } catch {}
      }
      setTabs();
      load();
      pollCollection();
      setInterval(pollCollection, 10000);
