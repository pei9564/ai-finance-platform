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
