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
