      function jobStage(j) {
        const names = {
          queued: "排隊中",
          starting: "準備中",
          downloading: "下載音訊中",
          validating: "檢查音訊中",
          transcribing: "轉錄中",
          saving: "儲存逐字稿中",
          done: "已完成",
        };
        return (
          (names[j.stage] || labels[j.status] || "處理中") +
          (j.progress == null ? "…" : ` · ${j.progress}%`)
        );
      }
      function duration(value) {
        const sec = Math.max(0, Math.round(Number(value) || 0));
        return `${Math.floor(sec / 60)} 分 ${sec % 60} 秒`;
      }
      function showResult(d, id) {
        $("resultTitle").textContent = d.topic || "你的逐字稿";
        $("resultBadge").textContent = "已完成";
        statusEl.textContent = `轉錄完成 · ${d.language || "自動偵測"} · ${duration(d.duration)}`;
        $("progress").hidden = true;
        $("resultEmpty").hidden = true;
        $("resultContent").hidden = false;
        resultEl.value = d.text || "";
        loadNotes(id);
        segments = parseSrt(d.srt);
        renderTranscript();
        $("resultMeta").textContent =
          `${(d.text || "").length.toLocaleString()} 字元 · 原始逐字稿 · SRT 下載包含時間軸`;
        for (const [el, format] of [
          ["exportSrt", "srt"],
          ["exportMarkdown", "markdown"],
          ["exportJson", "json"],
        ])
          $(el).href =
            "/job/" + encodeURIComponent(id) + "/export?format=" + format;
      }
      function pollJob(id) {
        resetNotes();
        clearTimeout(pollTimer);
        const version = ++pollVersion;
        activeJob = id;
        saveWorkspace();
        document.title = "處理中 · Voice Notes";
        $("transcriptSearch").value = "";
        matchIndex = 0;
        segments = [];
        $("resumePoll").hidden = true;
        $("resultContent").hidden = true;
        $("resultEmpty").hidden = false;
        $("resultTitle").textContent = "你的逐字稿";
        $("resultBadge").textContent = "處理中";
        statusEl.textContent = "正在取得任務進度…";
        $("progress").hidden = false;
        $("progress").removeAttribute("value");
        resultEl.value = "";
        drawJobs(true);
        let seenPending = false;
        const tick = async () => {
          try {
            const d = await api("/job/" + encodeURIComponent(id));
            if (version !== pollVersion) return;
            $("resultTitle").textContent = d.topic || "你的逐字稿";
            $("resultBadge").textContent = labels[d.status] || "處理中";
            if (d.status === "done") {
              showResult(d, id);
              document.title = "✓ 轉錄完成 · Voice Notes";
              if (seenPending) notifyFinished(d);
              return;
            }
            if (d.status === "error") {
              document.title = "轉錄未完成 · Voice Notes";
              statusEl.textContent =
                "任務處理失敗：" +
                (d.error || "未知錯誤") +
                (d.retry_hint ? " · " + d.retry_hint : "") +
                "。可到「任務」重試。";
              $("progress").hidden = true;
              return;
            }
            seenPending = true;
            statusEl.textContent =
              d.status === "queued"
                ? "排隊中，輪到這個任務後會自動開始。"
                : jobStage(d);
            if (d.progress == null) $("progress").removeAttribute("value");
            else $("progress").value = d.progress;
            pollTimer = setTimeout(tick, 3000);
          } catch (e) {
            if (version !== pollVersion) return;
            if (e.status === 404) {
              activeJob = null;
              resetNotes();
              saveWorkspace();
              statusEl.textContent =
                "這個任務已不存在，請從「任務」選擇其他項目。";
              $("progress").hidden = true;
              $("resultBadge").textContent = "找不到任務";
              document.title = baseTitle;
              return;
            }
            statusEl.textContent = "查詢失敗：" + e.message;
            $("progress").hidden = true;
            $("resumePoll").hidden = false;
            $("resultBadge").textContent = "連線中斷";
          }
        };
        tick();
      }
      $("resumePoll").onclick = () => activeJob && pollJob(activeJob);
      function viewJobResult(id) {
        pollJob(id);
        $("resultSection").scrollIntoView({
          behavior: "smooth",
          block: "nearest",
        });
      }
      $("copyResult").onclick = async () => {
        try {
          await navigator.clipboard.writeText(resultEl.value);
          toast("已複製全文");
        } catch {
          readingMode = "text";
          saveWorkspace();
          renderTranscript();
          resultEl.focus();
          resultEl.select();
          toast("請按 Ctrl+C（Mac：⌘C）複製已選取的文字。");
        }
      };
      $("downloadText").onclick = () => {
        const url = URL.createObjectURL(
          new Blob([resultEl.value], { type: "text/plain;charset=utf-8" }),
        );
        const a = document.createElement("a");
        a.href = url;
        a.download = "transcript.txt";
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      };
