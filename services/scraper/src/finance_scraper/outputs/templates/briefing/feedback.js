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
