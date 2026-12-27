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
