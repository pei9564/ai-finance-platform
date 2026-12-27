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
