      function showPreferences(data) {
        preferences = data;
        $("interestCards").replaceChildren();
        if (!data.interests?.length)
          $("interestCards").append(
            el("p", "還沒設定，可以從下方範例開始。", "note"),
          );
        for (const entry of data.interests || []) {
          const box = el("div", null, "interest-card");
          const edit = el("button", entry.name, "text-button");
          edit.onclick = () => openInterest(entry);
          const remove = el("button", "移除", "text-button");
          remove.setAttribute("aria-label", "移除興趣 " + entry.name);
          remove.onclick = async () => {
            if (!confirm(`移除「${entry.name}」？已產生的今日清單不會改變。`))
              return;
            remove.disabled = true;
            try {
              await api(
                `/api/briefing/interests/${entry.id}?revision=${preferences.revision}`,
                { method: "DELETE" },
              );
              await load();
            } catch (e) {
              status(e.message);
              remove.disabled = false;
            }
          };
          box.append(edit, el("p", entry.keywords.join(" · "), "note"), remove);
          $("interestCards").append(box);
        }
        $("topicChips").replaceChildren();
        if (!data.topics?.length)
          $("topicChips").append(el("span", "還沒有關注主題", "note"));
        for (const topic of data.topics || []) {
          const b = el("button", topic + " ×", "chip");
          b.setAttribute("aria-label", "取消關注 " + topic);
          b.onclick = () => openFeedback(null, "unfollow", topic);
          $("topicChips").append(b);
        }
        $("mutedChips").replaceChildren();
        $("mutedSection").hidden = !(data.muted_topics || []).length;
        for (const topic of data.muted_topics || []) {
          const b = el("button", topic + " ×", "chip");
          b.setAttribute("aria-label", "恢復 " + topic + " 的排序");
          b.onclick = () => openFeedback(null, "unmute", topic);
          $("mutedChips").append(b);
        }
      }
      function resetInterestPreview() {
        interestRevision = null;
        $("saveInterest").disabled = true;
        $("interestPreview").hidden = true;
      }
      function interestBody() {
        return {
          id: editingInterest?.id || null,
          name: $("interestName").value.trim(),
          keywords: $("interestKeywords")
            .value.split(/[,，\n]/)
            .map((x) => x.trim())
            .filter(Boolean),
        };
      }
      function openInterest(entry = null) {
        editingInterest = entry;
        $("interestName").value = entry?.name || "";
        $("interestKeywords").value = (entry?.keywords || []).join(", ");
        $("interestError").hidden = true;
        resetInterestPreview();
        $("interestDialog").showModal();
        $("interestName").focus();
      }
      $("addInterest").onclick = () => openInterest();
      $("closeInterest").onclick = () => {
        if (!interestBusy) $("interestDialog").close();
      };
      $("interestDialog").addEventListener("cancel", (e) => {
        if (interestBusy) e.preventDefault();
      });
      for (const [name, words] of [
        ["兩台電腦跑 k3s", ["k3s", "Kubernetes", "Tailscale"]],
        [
          "本機語音轉文字",
          ["Whisper", "語音辨識", "speech recognition", "transcription"],
        ],
        ["台灣半導體動態", ["台積電", "TSMC", "半導體", "semiconductor"]],
      ]) {
        const b = el("button", name, "chip");
        b.type = "button";
        b.onclick = () => {
          $("interestName").value = name;
          $("interestKeywords").value = words.join(", ");
          resetInterestPreview();
        };
        $("interestPresets").append(b);
      }
      $("interestName").oninput = resetInterestPreview;
      $("interestKeywords").oninput = resetInterestPreview;
      function setInterestBusy(busy) {
        interestBusy = busy;
        $("interestForm")
          .querySelectorAll("button,input")
          .forEach((b) => (b.disabled = busy));
        $("saveInterest").disabled = busy || !interestRevision;
      }
      $("previewInterest").onclick = async () => {
        if (!$("interestForm").reportValidity()) return;
        resetInterestPreview();
        setInterestBusy(true);
        $("interestError").hidden = true;
        try {
          const data = await api("/api/briefing/interests/preview", {
            method: "POST",
            body: JSON.stringify(interestBody()),
          });
          interestRevision = data.revision;
          $("interestPreview").replaceChildren(
            el(
              "p",
              `近期未讀有 ${data.matched_count} 篇符合${data.limited ? "（以最近 1,500 篇估計）" : ""}。`,
            ),
          );
          data.examples.forEach((e) =>
            $("interestPreview").append(el("p", e.title)),
          );
          $("interestPreview").hidden = false;
        } catch (e) {
          $("interestError").textContent = e.message;
          $("interestError").hidden = false;
        } finally {
          setInterestBusy(false);
        }
      };
      $("interestForm").onsubmit = async (e) => {
        e.preventDefault();
        if (!interestRevision || interestBusy) return;
        setInterestBusy(true);
        try {
          await api("/api/briefing/interests", {
            method: "POST",
            body: JSON.stringify({
              ...interestBody(),
              revision: interestRevision,
            }),
          });
          $("interestDialog").close();
          notice("具體興趣已儲存，新的精選將依此挑選。");
          await load();
        } catch (e) {
          resetInterestPreview();
          $("interestError").textContent = e.message;
          $("interestError").hidden = false;
        } finally {
          setInterestBusy(false);
        }
      };
