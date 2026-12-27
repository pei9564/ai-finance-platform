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
