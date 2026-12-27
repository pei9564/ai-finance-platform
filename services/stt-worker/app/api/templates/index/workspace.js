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
