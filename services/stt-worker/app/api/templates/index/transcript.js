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
