      const $ = (id) => document.getElementById(id);
      const statusEl = $("status"),
        resultEl = $("result");
      let activeJob = null,
        pollTimer = null,
        pollVersion = 0,
        jobsTimer = null,
        jobs = [],
        jobsLoading = false,
        jobsSignature = "",
        toastTimer;
      let currentTab = "url",
        readingMode = "timeline",
        segments = [],
        matchIndex = 0,
        uploadRequest = null,
        notificationsEnabled = false;
      const stateKey = "voice-notes.workspace.v1",
        baseTitle = document.title;
      const labels = {
        queued: "排隊中",
        running: "轉錄中",
        done: "已完成",
        error: "未完成",
      };
      function toast(message) {
        $("toast").textContent = message;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => ($("toast").textContent = ""), 4500);
      }
      function switchTab(key, focus = false) {
        currentTab = key;
        saveWorkspace();
        document.querySelectorAll(".tab").forEach((t) => {
          const selected = t.dataset.tab === key;
          t.classList.toggle("active", selected);
          t.setAttribute("aria-selected", selected);
          t.tabIndex = selected ? 0 : -1;
          if (selected && focus) t.focus();
        });
        document
          .querySelectorAll(".panel")
          .forEach((p) =>
            p.classList.toggle("active", p.id === "panel-" + key),
          );
        clearInterval(jobsTimer);
        if (key === "jobs") {
          renderJobs();
          jobsTimer = setInterval(renderJobs, 5000);
        }
      }
      const tabs = [...document.querySelectorAll(".tab")];
      tabs.forEach((t, i) => {
        t.onclick = () => switchTab(t.dataset.tab);
        t.onkeydown = (e) => {
          let n;
          if (e.key === "ArrowRight") n = (i + 1) % tabs.length;
          if (e.key === "ArrowLeft") n = (i + tabs.length - 1) % tabs.length;
          if (e.key === "Home") n = 0;
          if (e.key === "End") n = tabs.length - 1;
          if (n != null) {
            e.preventDefault();
            switchTab(tabs[n].dataset.tab, true);
          }
        };
      });
      async function api(path, options) {
        const r = await fetch(path, options);
        let d;
        try {
          d = await r.json();
        } catch {
          throw new Error("服務暫時無法回應，請稍後重試。");
        }
        if (!r.ok) {
          const detail = d.detail;
          const error = new Error(
            typeof detail === "string"
              ? detail
              : Array.isArray(detail)
                ? detail.map((x) => x.msg).join("；")
                : `請求失敗（${r.status}），請稍後重試。`,
          );
          error.status = r.status;
          throw error;
        }
        return d;
      }
      function validUrl(value) {
        try {
          return ["https:", "http:"].includes(new URL(value).protocol);
        } catch {
          return false;
        }
      }
      function formError(key, message, field) {
        $("message-" + key).textContent = message;
        statusEl.textContent = message;
        if (field) $(field).focus();
      }
      function fileDescription() {
        const f = $("file").files[0];
        $("fileName").textContent = f
          ? `${f.name} · ${(f.size / 1024 / 1024).toFixed(1)} MB`
          : "";
      }
      $("file").onchange = fileDescription;
      const dropzone = $("dropzone");
      ["dragenter", "dragover"].forEach((name) =>
        dropzone.addEventListener(name, (e) => {
          e.preventDefault();
          dropzone.classList.add("drag");
        }),
      );
      ["dragleave", "drop"].forEach((name) =>
        dropzone.addEventListener(name, () =>
          dropzone.classList.remove("drag"),
        ),
      );
      dropzone.addEventListener("drop", (e) => {
        e.preventDefault();
        if (uploadRequest) return;
        if (e.dataTransfer.files.length !== 1) {
          formError("file", "一次請選擇一個音訊檔案。", "file");
          return;
        }
        $("file").files = e.dataTransfer.files;
        fileDescription();
      });
      for (const key of ["url", "file", "feed"])
        $("panel-" + key).onsubmit = (e) => {
          e.preventDefault();
          submit(key);
        };
      async function submit(key) {
        const button = $("submit-" + key);
        if (button.disabled) return;
        $("message-" + key).textContent = "";
        const fd = new FormData();
        if (key === "file") {
          const f = $("file").files[0];
          if (!f) return formError(key, "請選擇檔案", "file");
          if (!/\.(m4a|mp3|wav|aac|ogg|flac|mp4)$/i.test(f.name))
            return formError(key, "請選擇支援的音訊或影片格式。", "file");
          if (f.size === 0)
            return formError(key, "檔案是空的，請重新選擇。", "file");
          if (f.size > __MAXBYTES__)
            return formError(
              key,
              "檔案超過 __MAXMB__ MB 上限，請先壓縮或分段。",
              "file",
            );
          fd.append("file", f);
        } else {
          const value = $(key).value.trim();
          if (!value)
            return formError(
              key,
              key === "url" ? "請輸入網址" : "請輸入 RSS 網址",
              key,
            );
          if (!validUrl(value))
            return formError(key, "請輸入完整的 http 或 https 網址。", key);
          fd.append(key === "feed" ? "feed_url" : "url", value);
        }
        if (key === "feed") {
          const limit = Number($("feedLimit").value);
          if (!Number.isInteger(limit) || limit < 1 || limit > __MAXFEED__)
            return formError(
              key,
              "請輸入 1 到 __MAXFEED__ 之間的集數。",
              "feedLimit",
            );
          fd.append("limit", limit);
        } else fd.append("topic", $("topic-" + key).value.trim());
        fd.append("language", $("lang-" + key).value);
        fd.append("batch_size", $("batch-" + key).value);
        const label = button.textContent;
        button.disabled = true;
        button.textContent = key === "file" ? "上傳中，請稍候…" : "建立任務中…";
        $("message-" + key).textContent =
          key === "file" ? "正在上傳，完成前請保持此頁開啟。" : "正在建立任務…";
        try {
          const d =
            key === "file"
              ? await uploadFile(fd)
              : await api("/transcribe_" + key, { method: "POST", body: fd });
          $("message-" + key).textContent =
            "任務已建立，可在「任務」查看進度。";
          if (key === "feed") {
            $("feedStatus").textContent = d.count
              ? `已排入 ${d.count} 集，到「任務」查看各集進度。`
              : "這個 RSS 沒有可轉錄的音訊集數。";
          } else {
            pollJob(d.job_id);
            $("resultSection").scrollIntoView({
              behavior: "smooth",
              block: "nearest",
            });
          }
        } catch (e) {
          formError(key, e.message);
        } finally {
          button.disabled = false;
          button.textContent = label;
        }
      }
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
      function el(tag, className, text) {
        const n = document.createElement(tag);
        if (className) n.className = className;
        if (text != null) n.textContent = text;
        return n;
      }
      function action(label, fn, danger = false) {
        const b = el("button", "btn-sm" + (danger ? " danger" : ""), label);
        b.onclick = async (e) => {
          e.stopPropagation();
          b.disabled = true;
          try {
            await fn();
            await renderJobs();
          } catch (err) {
            toast(err.message);
          } finally {
            b.disabled = false;
          }
        };
        return b;
      }
      function drawJobs(force = false) {
        const query = $("jobSearch").value.trim().toLowerCase(),
          filter = $("jobFilter").value;
        const signature = JSON.stringify([
          jobs,
          query,
          filter,
          activeJob,
          libraryQuery,
        ]);
        if (!force && signature === jobsSignature) return;
        jobsSignature = signature;
        const box = $("jobsList");
        box.replaceChildren();
        box.appendChild(
          el(
            "div",
            "jobs-header",
            `共 ${jobs.length} 筆 · ${jobs.filter((j) => j.status === "queued").length} 筆排隊中`,
          ),
        );
        const visible = jobs.filter(
          (j) =>
            (usesLibrary()
              ? libraryQuery === query
              : (j.topic || j.id).toLowerCase().includes(query)) &&
            (filter === "all" ||
              (filter === "active"
                ? ["running", "queued"].includes(j.status)
                : j.status === filter)),
        );
        if (!visible.length) {
          box.appendChild(
            el(
              "div",
              "jobs-empty",
              jobs.length || usesLibrary()
                ? "沒有符合條件的任務。試試其他關鍵字或狀態。"
                : "還沒有任務。貼上連結或上傳音檔，建立第一份逐字稿。",
            ),
          );
          return;
        }
        visible.forEach((j) => {
          const row = el(
              "div",
              "jobrow" + (j.id === activeJob ? " selected" : ""),
            ),
            heading = el("div", "job-heading"),
            title = el("div", "job-title");
          const open = el("button", "", j.topic || "未命名轉錄");
          open.onclick = () => viewJobResult(j.id);
          title.appendChild(open);
          heading.append(
            title,
            el(
              "span",
              "badge " + j.status,
              j.status === "running"
                ? jobStage(j)
                : labels[j.status] || j.status,
            ),
          );
          row.appendChild(heading);
          const when = new Date(j.created_at);
          const time = Number.isNaN(when.getTime())
            ? ""
            : when.toLocaleString("zh-TW", {
                month: "short",
                day: "numeric",
                hour: "2-digit",
                minute: "2-digit",
              });
          row.appendChild(
            el(
              "div",
              "job-meta",
              ({ file: "檔案上傳", url: "連結", feed: "Podcast" }[j.type] ||
                "轉錄") +
                " · " +
                time,
            ),
          );
          const actions = el("div", "job-actions");
          actions.appendChild(
            action(j.favorite ? "取消收藏" : "收藏任務", () =>
              api("/job/" + encodeURIComponent(j.id) + "/library", {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ favorite: !j.favorite }),
              }),
            ),
          );
          actions.appendChild(action("名稱與標籤", () => editJob(j)));
          if ((j.tags || []).length)
            row.appendChild(
              el("p", "hint", j.tags.map((t) => "#" + t).join(" ")),
            );
          if (j.status === "done") {
            actions.appendChild(
              action("閱讀逐字稿", () => viewJobResult(j.id)),
            );
            for (const [format, label] of [
              ["json", "JSON"],
              ["markdown", "Markdown"],
              ["srt", "SRT"],
            ]) {
              const a = el("a", "btn-sm", label);
              a.href =
                "/job/" + encodeURIComponent(j.id) + "/export?format=" + format;
              actions.appendChild(a);
            }
          } else if (j.status === "queued")
            actions.appendChild(
              action("取消", () =>
                api("/job/" + encodeURIComponent(j.id) + "/cancel", {
                  method: "POST",
                }),
              ),
            );
          else if (j.status === "error") {
            actions.appendChild(
              action("重試", async () => {
                const d = await api(
                  "/job/" + encodeURIComponent(j.id) + "/retry",
                  { method: "POST" },
                );
                pollJob(d.job_id || j.id);
              }),
            );
          }
          if (j.status !== "running")
            actions.appendChild(
              action(
                "刪除",
                async () => {
                  if (
                    !confirm("確定刪除這個任務與對應的逐字稿？此操作無法復原。")
                  )
                    return;
                  await api("/job/" + encodeURIComponent(j.id), {
                    method: "DELETE",
                  });
                  if (activeJob === j.id) {
                    clearTimeout(pollTimer);
                    ++pollVersion;
                    activeJob = null;
                    resetNotes();
                    saveWorkspace();
                    document.title = baseTitle;
                    $("resultContent").hidden = true;
                    $("resultEmpty").hidden = false;
                    $("progress").hidden = true;
                    $("resumePoll").hidden = true;
                    $("resultTitle").textContent = "你的逐字稿";
                    $("resultBadge").textContent = "等待開始";
                    statusEl.textContent = "任務已刪除。";
                    resultEl.value = "";
                  }
                },
                true,
              ),
            );
          row.appendChild(actions);
          if (j.status === "error")
            row.appendChild(
              el(
                "div",
                "job-error",
                (j.error || "") + (j.retry_hint ? " · " + j.retry_hint : ""),
              ),
            );
          box.appendChild(row);
        });
      }
      async function renderJobs() {
        $("jobSearch").placeholder = usesLibrary()
          ? "搜尋標題、逐字稿或標籤…"
          : "搜尋標題…";
        const version = ++jobsQueryVersion,
          query = $("jobSearch").value.trim().toLowerCase();
        try {
          const params = new URLSearchParams({
            q: query,
            tag: $("tagFilter").value.trim(),
            favorite: String($("favoriteOnly").checked),
            status: $("jobFilter").value,
            page: String(libraryPage),
          });
          const d = await api(usesLibrary() ? "/library?" + params : "/jobs");
          if (version !== jobsQueryVersion) return;
          jobs = d.jobs;
          libraryQuery = query;
          libraryTotal = d.total || 0;
          $("libraryPages").hidden = !usesLibrary();
          $("libraryCount").textContent =
            `第 ${libraryPage} 頁 · 共 ${libraryTotal} 筆`;
          $("previousJobs").disabled = libraryPage <= 1;
          $("nextJobs").disabled = libraryPage * 50 >= libraryTotal;
          drawJobs();
        } catch (e) {
          if (version !== jobsQueryVersion) return;
          jobsSignature = "";
          $("jobsList").textContent =
            "載入失敗：" + e.message + " 點「重新整理任務」再試一次。";
        }
      }
      $("jobSearch").oninput = () => {
        saveWorkspace();
        if (usesLibrary()) {
          clearTimeout(libraryTimer);
          libraryTimer = setTimeout(changeLibrary, 250);
        } else drawJobs();
      };
      $("jobFilter").onchange = () => {
        saveWorkspace();
        if (usesLibrary()) changeLibrary();
        else drawJobs();
      };
      $("refreshJobs").onclick = () => renderJobs();
      async function cancelAll() {
        if (!confirm("確定取消所有排隊中的任務？正在轉錄的任務會繼續。"))
          return;
        try {
          const d = await api("/jobs/cancel-all", { method: "POST" });
          $("cancelMsg").textContent = d.message;
          await renderJobs();
        } catch (e) {
          $("cancelMsg").textContent = "取消失敗：" + e.message;
        }
      }
      async function pollGpu() {
        try {
          const d = await api("/gpu");
          if (!d.available) {
            $("gpu").textContent =
              "GPU 資訊暫時無法取得；轉錄狀態請見任務進度。";
            return;
          }
          $("gpu").textContent =
            `GPU 使用率 ${d.util}% · 記憶體 ${Math.round(d.mem_used)} / ${Math.round(d.mem_total)} MiB · 溫度 ${Math.round(d.temp)}°C`;
          $("gpu").className = "gpubar" + (d.temp >= 85 ? " hot" : "");
        } catch {
          $("gpu").textContent = "服務狀態暫時無法取得。";
        }
      }
      const service = document.querySelector(".service");
      let gpuTimer;
      service.addEventListener("toggle", () => {
        clearInterval(gpuTimer);
        if (service.open) {
          pollGpu();
          gpuTimer = setInterval(pollGpu, 5000);
        }
      });
      function saveWorkspace() {
        try {
          const url = new URL(location.href);
          if (activeJob) url.searchParams.set("job", activeJob);
          else url.searchParams.delete("job");
          history.replaceState(null, "", url);
        } catch {}

        try {
          localStorage.setItem(
            stateKey,
            JSON.stringify({
              tab: currentTab,
              job: activeJob,
              query: $("jobSearch").value,
              filter: $("jobFilter").value,
              mode: readingMode,
              scope: $("jobScope").value,
              favorite: $("favoriteOnly").checked,
              tag: $("tagFilter").value,
              notifications: notificationsEnabled,
            }),
          );
        } catch {
          /* Storage may be disabled; the workspace still works. */
        }
      }
      function parseSrt(srt) {
        if (typeof srt !== "string") return [];
        return srt
          .replace(/\r/g, "")
          .trim()
          .split(/\n\s*\n/)
          .flatMap((block) => {
            const lines = block.split("\n");
            const index = lines.findIndex((line) =>
              /^\d{2,}:\d{2}:\d{2}[,.]\d{3}\s+-->\s+\d{2,}:\d{2}:\d{2}[,.]\d{3}/.test(
                line,
              ),
            );
            if (index < 0 || index === lines.length - 1) return [];
            return [
              {
                time: lines[index].replaceAll(",", "."),
                text: lines.slice(index + 1).join("\n"),
              },
            ];
          });
      }
      function highlighted(text, query) {
        const fragment = document.createDocumentFragment();
        let cursor = 0;
        const lower = text.toLowerCase(),
          needle = query.toLowerCase();
        while (needle) {
          const i = lower.indexOf(needle, cursor);
          if (i < 0) break;
          fragment.append(
            document.createTextNode(text.slice(cursor, i)),
            el("mark", "", text.slice(i, i + query.length)),
          );
          cursor = i + query.length;
        }
        fragment.append(document.createTextNode(text.slice(cursor)));
        return fragment;
      }
      function textMatches(query) {
        const matches = [],
          text = resultEl.value.toLowerCase(),
          needle = query.toLowerCase();
        if (!needle) return matches;
        let i = 0;
        while ((i = text.indexOf(needle, i)) !== -1) {
          matches.push(i);
          i += needle.length;
        }
        return matches;
      }
      function renderTranscript() {
        const timeline = readingMode === "timeline" && segments.length > 0,
          query = $("transcriptSearch").value.trim();
        $("timelineMode").disabled = !segments.length;
        $("timelineMode").setAttribute("aria-pressed", String(timeline));
        $("textMode").setAttribute("aria-pressed", String(!timeline));
        $("segments").hidden = !timeline;
        resultEl.hidden = timeline;
        $("segments").replaceChildren();
        $("previousMatch").hidden = timeline;
        $("nextMatch").hidden = timeline;
        if (timeline) {
          const visible = segments.filter((s) =>
            s.text.toLowerCase().includes(query.toLowerCase()),
          );
          $("searchSummary").textContent = query
            ? `${visible.length} / ${segments.length} 段符合搜尋`
            : `共 ${segments.length} 個時間軸段落`;
          if (!visible.length)
            $("segments").appendChild(
              el(
                "p",
                "jobs-empty",
                "找不到符合的段落，請換個關鍵字或清除搜尋。",
              ),
            );
          visible.forEach((s) => {
            const row = el("article", "segment"),
              head = el("div", "segment-head"),
              copy = el("button", "btn-sm", "複製這段");
            copy.onclick = async () => {
              try {
                await navigator.clipboard.writeText(s.text);
                toast("已複製段落");
              } catch {
                $("copySegmentText").value = s.text;
                $("copyDialog").showModal();
                $("copySegmentText").focus();
                $("copySegmentText").select();
              }
            };
            head.append(el("span", "segment-time", s.time), copy);
            const text = el("p");
            text.append(highlighted(s.text, query));
            row.append(head, text);
            $("segments").appendChild(row);
          });
        } else {
          const matches = textMatches(query);
          matchIndex = matches.length
            ? ((matchIndex % matches.length) + matches.length) % matches.length
            : 0;
          $("previousMatch").disabled = !matches.length;
          $("nextMatch").disabled = !matches.length;
          $("searchSummary").textContent =
            (segments.length
              ? ""
              : "這份逐字稿沒有可用的時間軸，已顯示純文字。 ") +
            (query
              ? matches.length
                ? `第 ${matchIndex + 1} / ${matches.length} 個符合結果`
                : "找不到符合的文字。"
              : "");
          if (matches.length)
            resultEl.setSelectionRange(
              matches[matchIndex],
              matches[matchIndex] + query.length,
            );
          else resultEl.setSelectionRange(0, 0);
        }
      }
      $("timelineMode").onclick = () => {
        readingMode = "timeline";
        matchIndex = 0;
        saveWorkspace();
        renderTranscript();
      };
      $("textMode").onclick = () => {
        readingMode = "text";
        matchIndex = 0;
        saveWorkspace();
        renderTranscript();
      };
      $("transcriptSearch").oninput = () => {
        matchIndex = 0;
        renderTranscript();
      };
      $("clearTranscriptSearch").onclick = () => {
        $("transcriptSearch").value = "";
        matchIndex = 0;
        renderTranscript();
        $("transcriptSearch").focus();
      };
      $("previousMatch").onclick = () => {
        matchIndex--;
        renderTranscript();
        resultEl.focus();
      };
      $("nextMatch").onclick = () => {
        matchIndex++;
        renderTranscript();
        resultEl.focus();
      };
      function uploadFile(fd) {
        return new Promise((resolve, reject) => {
          const xhr = new XMLHttpRequest();
          uploadRequest = xhr;
          $("file").disabled = true;
          $("uploadInfo").hidden = false;
          $("uploadProgress").value = 0;
          $("uploadStatus").textContent = "準備上傳…";
          $("cancelUpload").disabled = false;
          function cleanup() {
            if (uploadRequest === xhr) uploadRequest = null;
            $("file").disabled = false;
            $("cancelUpload").disabled = true;
          }
          xhr.open("POST", "/transcribe_file");
          xhr.upload.onprogress = (e) => {
            if (e.lengthComputable) {
              const percent = Math.round((e.loaded / e.total) * 100);
              $("uploadProgress").value = percent;
              $("uploadStatus").textContent =
                `${percent}% · 已傳送 ${(e.loaded / 1048576).toFixed(1)} / ${(e.total / 1048576).toFixed(1)} MB`;
            } else {
              $("uploadProgress").removeAttribute("value");
              $("uploadStatus").textContent =
                `已傳送 ${(e.loaded / 1048576).toFixed(1)} MB`;
            }
          };
          xhr.upload.onload = () => {
            $("uploadProgress").value = 100;
            $("uploadStatus").textContent =
              "100% · 上傳完成，等待服務建立任務…";
            $("cancelUpload").disabled = true;
          };
          xhr.onload = () => {
            cleanup();
            let data;
            try {
              data = JSON.parse(xhr.responseText);
            } catch {
              reject(new Error("服務回應異常，請先到「任務」確認是否已建立。"));
              return;
            }
            if (xhr.status < 200 || xhr.status >= 300) {
              $("uploadStatus").textContent = "服務未接受上傳";
              reject(
                new Error(
                  typeof data.detail === "string"
                    ? data.detail
                    : "上傳失敗，請檢查檔案後重試。",
                ),
              );
              return;
            }
            $("uploadStatus").textContent = "100% · 上傳完成，任務已建立";
            resolve(data);
          };
          xhr.onerror = () => {
            cleanup();
            $("uploadStatus").textContent = "上傳連線中斷";
            reject(
              new Error(
                "上傳連線中斷，請先到「任務」確認是否已建立，再重新上傳。",
              ),
            );
          };
          xhr.onabort = () => {
            cleanup();
            $("uploadStatus").textContent = "已停止上傳";
            reject(
              new Error(
                "已停止上傳。若音檔已送達服務，請到「任務」確認是否已建立。",
              ),
            );
          };
          xhr.send(fd);
        });
      }
      $("cancelUpload").onclick = () => uploadRequest?.abort();
      window.addEventListener("beforeunload", (e) => {
        if (uploadRequest) {
          e.preventDefault();
          e.returnValue = "";
        }
      });
      function updateNotificationControl() {
        const supported = "Notification" in window && window.isSecureContext;
        $("enableNotifications").disabled = !supported;
        $("enableNotifications").textContent = notificationsEnabled
          ? "關閉完成通知"
          : "開啟完成通知";
        $("notificationStatus").textContent = !supported
          ? "此連線不支援桌面通知；可使用 localhost 或 HTTPS。分頁標題仍會顯示完成狀態。"
          : Notification.permission === "denied"
            ? "通知已被瀏覽器封鎖，可在網站設定調整。"
            : notificationsEnabled
              ? "保持頁面開啟，正在查看的任務完成時會通知你。"
              : "通知預設關閉，點擊按鈕才會要求權限。";
      }
      $("enableNotifications").onclick = async () => {
        try {
          notificationsEnabled = notificationsEnabled
            ? false
            : (await Notification.requestPermission()) === "granted";
          saveWorkspace();
          updateNotificationControl();
        } catch {
          toast("目前無法啟用通知，請檢查瀏覽器設定。");
        }
      };
      function notifyFinished(d) {
        if (
          !notificationsEnabled ||
          !("Notification" in window) ||
          Notification.permission !== "granted"
        )
          return;
        try {
          const notification = new Notification("逐字稿已完成", {
            body: d.topic || "回到 Voice Notes 查看結果。",
            tag: "voice-notes-" + d.id,
          });
          notification.onclick = () => {
            window.focus();
            notification.close();
          };
        } catch {
          /* Some mobile browsers require a service worker; the title still updates. */
        }
      }
      function restoreWorkspace() {
        let state = {};
        try {
          const value = JSON.parse(localStorage.getItem(stateKey) || "{}");
          if (value && typeof value === "object") state = value;
        } catch {}
        if (["url", "file", "feed", "jobs"].includes(state.tab))
          currentTab = state.tab;
        if (typeof state.query === "string")
          $("jobSearch").value = state.query.slice(0, 500);
        if (["all", "active", "done", "error"].includes(state.filter))
          $("jobFilter").value = state.filter;
        if (["recent", "all"].includes(state.scope))
          $("jobScope").value = state.scope;
        $("favoriteOnly").checked = state.favorite === true;
        if (typeof state.tag === "string") $("tagFilter").value = state.tag;
        if (["timeline", "text"].includes(state.mode)) readingMode = state.mode;
        notificationsEnabled =
          state.notifications === true &&
          "Notification" in window &&
          Notification.permission === "granted";
        if (
          typeof state.job === "string" &&
          state.job.length > 0 &&
          state.job.length < 200
        )
          activeJob = state.job;
        const linkedJob = new URL(location.href).searchParams.get("job");
        if (linkedJob && linkedJob.length < 200) {
          activeJob = linkedJob;
          currentTab = "jobs";
        }
        switchTab(currentTab);
        updateNotificationControl();
        if (activeJob) pollJob(activeJob);
      }
      let notesTimer = null,
        notesVersion = 0,
        notesMode = "summary",
        notesData = {},
        notesJob = null,
        notesEnabled = false;
      const noteLabels = {
        summary: "重點摘要",
        minutes: "會議紀錄",
        actions: "待辦事項",
      };
      function resetNotes() {
        clearTimeout(notesTimer);
        ++notesVersion;
        notesJob = null;
        notesData = {};
        $("notesText").textContent = "";
        $("notesDownloads").hidden = true;
        $("notesStatus").textContent = "";
      }
      async function loadNotes(id) {
        resetNotes();
        notesJob = id;
        const version = notesVersion;
        const refresh = async () => {
          try {
            const data = await api("/job/" + encodeURIComponent(id) + "/notes");
            if (version !== notesVersion || activeJob !== id) return;
            notesData = data.notes || {};
            notesEnabled = data.enabled;
            $("generateNotes").disabled = !data.enabled;
            $("notesConfig").textContent = data.enabled
              ? "AI 整理可能有誤，請對照原始逐字稿。"
              : "尚未設定 AI 服務，請設定 VLLM_BASE_URL 與 VLLM_MODEL。";
            renderNotes();
            if (Object.values(notesData).some((n) => n.status === "running"))
              notesTimer = setTimeout(refresh, 2000);
          } catch (e) {
            if (version === notesVersion) {
              $("notesStatus").textContent = "無法載入 AI 整理：" + e.message;
              $("generateNotes").disabled = false;
            }
          }
        };
        await refresh();
      }
      function renderNotes() {
        const note = notesData[notesMode] || {};
        const view = $("noteVersion");
        view.replaceChildren();
        for (const [value, label] of [
          ["current", "目前版本（含我的修正）"],
          ["ai", "目前 AI 原版"],
          ["original", "最初 AI 原版"],
          ...(note.versions || []).map((v, i) => [
            "version:" + i,
            "舊版 " +
              (i + 1) +
              " · " +
              new Date(v.generated_at).toLocaleString("zh-TW"),
          ]),
        ]) {
          const option = el("option", "", label);
          option.value = value;
          view.appendChild(option);
        }
        view.value = noteView;
        if (!view.value) {
          noteView = "current";
          view.value = "current";
        }
        renderNoteContent();
        $("notesDownloads").hidden = !note.text;
        $("notesStatus").textContent =
          note.status === "running"
            ? `${note.stage} · 已整理 ${note.completed || 0} / ${note.chunks || 0} 段`
            : note.status === "error"
              ? note.error
              : note.status === "done"
                ? `${noteLabels[notesMode]} · ${note.model || "AI"} · ${new Date(note.generated_at).toLocaleString("zh-TW")}`
                : "選擇整理方式，再按「產生整理」。";
        if (note.text && note.status === "running")
          $("notesStatus").textContent += "（以下保留上一版）";
        if (note.text && note.status === "error")
          $("notesStatus").textContent += "（上一版與修正版仍保留）";
        $("generateNotes").textContent =
          note.status === "error"
            ? "重試整理"
            : note.status === "done"
              ? "已產生"
              : note.status === "running"
                ? "整理中…"
                : "產生整理";
        if (["running", "done"].includes(note.status))
          $("generateNotes").disabled = true;
        for (const [id, format] of [
          ["notesMarkdown", "markdown"],
          ["notesJson", "json"],
        ])
          $(id).href =
            "/job/" +
            encodeURIComponent(notesJob) +
            "/notes/" +
            notesMode +
            "/export?format=" +
            format +
            "&version=" +
            encodeURIComponent(noteView);
      }
      $("notesMode").onchange = () => {
        notesMode = $("notesMode").value;
        $("generateNotes").disabled = !notesEnabled;
        renderNotes();
      };
      $("refreshNotes").onclick = () => activeJob && loadNotes(activeJob);
      $("generateNotes").onclick = () => generateNote();
      function publicLink(config, port) {
        try {
          const url = config
            ? new URL(config, location.href)
            : new URL(location.origin);
          if (!config) {
            url.port = port;
            url.pathname = "/";
          }
          if (!["http:", "https:"].includes(url.protocol)) return null;
          return url.href;
        } catch {
          return null;
        }
      }
      const financeLink = publicLink(
        $("financeLink").dataset.url,
        $("financeLink").dataset.port,
      );
      if (financeLink) $("financeLink").href = financeLink;
      else $("financeLink").hidden = true;

      let libraryPage = 1,
        libraryTotal = 0,
        jobsQueryVersion = 0,
        libraryQuery = "",
        libraryTimer,
        editJobId = null;
      function usesLibrary() {
        return (
          $("jobScope").value === "all" ||
          $("favoriteOnly").checked ||
          $("tagFilter").value.trim()
        );
      }
      function changeLibrary() {
        libraryPage = 1;
        saveWorkspace();
        renderJobs();
      }
      $("jobScope").onchange = changeLibrary;
      $("favoriteOnly").onchange = changeLibrary;
      $("tagFilter").oninput = () => {
        clearTimeout(libraryTimer);
        libraryTimer = setTimeout(changeLibrary, 250);
      };
      $("previousJobs").onclick = () => {
        if (libraryPage > 1) {
          libraryPage--;
          renderJobs();
        }
      };
      $("nextJobs").onclick = () => {
        libraryPage++;
        renderJobs();
      };
      function editJob(j) {
        editJobId = j.id;
        $("jobTitleEdit").value = j.topic || "";
        $("jobTagsEdit").value = (j.tags || []).join(", ");
        $("jobEditStatus").textContent = "";
        $("jobEditDialog").showModal();
      }
      $("jobEditForm").onsubmit = async (e) => {
        e.preventDefault();
        const button = $("saveJobEdit");
        button.disabled = true;
        try {
          await api("/job/" + encodeURIComponent(editJobId) + "/library", {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              topic: $("jobTitleEdit").value,
              tags: $("jobTagsEdit")
                .value.split(/[,，]/)
                .map((t) => t.trim())
                .filter(Boolean),
            }),
          });
          $("jobEditDialog").close();
          await renderJobs();
          if (activeJob === editJobId) pollJob(activeJob);
        } catch (err) {
          $("jobEditStatus").textContent = err.message;
        } finally {
          button.disabled = false;
        }
      };
      $("cancelJobEdit").onclick = () => $("jobEditDialog").close();
      let noteView = "current",
        editingNoteVersion = null;
      function selectedNote() {
        const note = notesData[notesMode] || {};
        if (noteView === "original") return note.original || note;
        if (noteView.startsWith("version:"))
          return (note.versions || [])[Number(noteView.slice(8))] || note;
        return note;
      }
      function renderNoteContent() {
        const note = selectedNote(),
          text =
            noteView === "ai"
              ? note.text
              : (note.edited_text ?? note.text) || "";
        $("notesText").replaceChildren();
        const refs = new Map((note.references || []).map((r) => [r.id, r]));
        let cursor = 0;
        for (const match of text.matchAll(/\[S\d+\]/g)) {
          $("notesText").append(
            document.createTextNode(text.slice(cursor, match.index)),
          );
          const source = refs.get(match[0].slice(1, -1));
          if (source) {
            const button = el(
              "button",
              "btn-sm source-link",
              source.time
                ? source.time.split(" --> ")[0].replace(",", ".")
                : source.id,
            );
            button.title = "查看原文：" + source.quote.slice(0, 120);
            button.onclick = () => jumpSource(source);
            $("notesText").append(button);
          } else $("notesText").append(document.createTextNode(match[0]));
          cursor = match.index + match[0].length;
        }
        $("notesText").append(document.createTextNode(text.slice(cursor)));
        $("noteReferencesHint").textContent =
          note.text && !refs.size
            ? "這份結果未提供可定位引用；請自行對照原文。"
            : "";
        $("editNotes").disabled =
          !(notesData[notesMode] || {}).text ||
          (notesData[notesMode] || {}).status === "running";
        $("regenerateNotes").disabled =
          !notesEnabled || (notesData[notesMode] || {}).status === "running";
      }
      function jumpSource(source) {
        $("transcriptSearch").value = "";
        if (source.time && segments[source.index]) {
          readingMode = "timeline";
          renderTranscript();
          const row = $("segments").children[source.index];
          if (row) {
            row.scrollIntoView({ behavior: "smooth", block: "center" });
            row.tabIndex = -1;
            row.focus({ preventScroll: true });
            row.classList.add("source-highlight");
            setTimeout(() => row.classList.remove("source-highlight"), 3000);
          }
        } else {
          readingMode = "text";
          renderTranscript();
          const start = resultEl.value.indexOf(source.quote);
          if (start >= 0) {
            resultEl.focus();
            resultEl.setSelectionRange(start, start + source.quote.length);
          } else toast("無法定位原文，請使用逐字稿搜尋。");
        }
        saveWorkspace();
      }
      $("noteVersion").onchange = () => {
        noteView = $("noteVersion").value;
        renderNotes();
      };
      $("editNotes").onclick = () => {
        const note = notesData[notesMode] || {};
        editingNoteVersion = note.generated_at;
        $("notesEditText").value = note.edited_text ?? note.text ?? "";
        $("notesEditStatus").textContent = "";
        $("notesEditDialog").showModal();
      };
      $("cancelNotesEdit").onclick = () => $("notesEditDialog").close();
      $("notesEditForm").onsubmit = async (e) => {
        e.preventDefault();
        const button = $("saveNotesEdit");
        button.disabled = true;
        try {
          await api(
            "/job/" + encodeURIComponent(activeJob) + "/notes/" + notesMode,
            {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                text: $("notesEditText").value,
                generated_at: editingNoteVersion,
              }),
            },
          );
          $("notesEditDialog").close();
          await loadNotes(activeJob);
        } catch (err) {
          $("notesEditStatus").textContent = err.message;
        } finally {
          button.disabled = false;
        }
      };
      $("regenerateNotes").onclick = () => {
        if (confirm("重新產生會保留最初版本及最近 10 個舊版。要繼續嗎？"))
          generateNote(true);
      };
      async function generateNote(regenerate = false) {
        const id = activeJob,
          mode = notesMode,
          version = notesVersion;
        $("generateNotes").disabled = true;
        $("regenerateNotes").disabled = true;
        $("notesStatus").textContent = "正在提交整理…";
        try {
          await api("/job/" + encodeURIComponent(id) + "/notes/" + mode, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              regenerate,
              instruction: $("noteInstruction").value,
            }),
          });
          if (version === notesVersion && id === activeJob) await loadNotes(id);
        } catch (e) {
          if (version === notesVersion) {
            $("notesStatus").textContent = e.message;
            $("generateNotes").disabled = false;
            $("regenerateNotes").disabled = false;
          }
        }
      }

      restoreWorkspace();
