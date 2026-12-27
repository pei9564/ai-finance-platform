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
