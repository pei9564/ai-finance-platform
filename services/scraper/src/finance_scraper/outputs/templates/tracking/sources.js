      function render() {
        const query = $("sourceSearch").value.trim().toLocaleLowerCase(),
          kind = $("kindFilter").value,
          status = $("statusFilter").value,
          group = selectedCategory;
        const rows = sources
          .filter(
            (s) =>
              (group === "all" ||
                (group === "none" ? !s.category_id :
                  s.category_id === group || readingCategories.some(
                    (category) => category.id === s.category_id && category.parent_id === group
                  ))) &&
              (currentView === "all" ||
                (currentView === "new"
                  ? s.enabled && (s.content?.unread || 0) > 0
                  : currentView === "issues"
                    ? s.runtime?.status === "error"
                    : !s.enabled)) &&
              (!query ||
                (s.name + " " + s.url).toLocaleLowerCase().includes(query)) &&
              (kind === "all" || s.kind === kind) &&
              (status === "all" || s.enabled === (status === "active")),
          )
          .sort(
            (a, b) =>
              Number(!!b.pinned) - Number(!!a.pinned) ||
              (a.group || "").localeCompare(b.group || "") ||
              a.name.localeCompare(b.name),
          );
        const label = group === "none" ? "未分類" :
          categoryPath(readingCategories.find((category) => category.id === group));
        $("listCaption").textContent =
          (label ? label + " · " : "") + `顯示 ${rows.length} / ${sources.length} 個來源`;
        $("sourceList").replaceChildren();
        if (!rows.length) {
          const box = node("div", null, "empty");
          box.append(
            node(
              "h2",
              sources.length
                ? currentView === "new"
                  ? "目前沒有未讀內容"
                  : currentView === "issues"
                    ? "來源目前沒有收集錯誤"
                    : "沒有符合條件的來源"
                : "開始建立你的追蹤清單",
            ),
            node(
              "p",
              sources.length
                ? "換個關鍵字，或清除篩選看看。"
                : "貼上喜歡的網站或頻道網址，就能集中查看更新。",
              "hint",
            ),
          );
          const button = node(
            "button",
            sources.length ? "清除篩選" : "＋ 新增第一個來源",
            "button primary",
          );
          button.onclick = sources.length
            ? () => {
                $("sourceSearch").value = "";
                $("kindFilter").value = "all";
                $("statusFilter").value = "all";
                selectedCategory = "all";
                renderCategories();
                currentView = "all";
                document
                  .querySelectorAll("[data-view]")
                  .forEach((b) =>
                    b.setAttribute(
                      "aria-pressed",
                      String(b.dataset.view === "all"),
                    ),
                  );
                render();
              }
            : openAdd;
          box.append(button);
          $("sourceList").append(box);
          return;
        }
        rows.forEach((s) => {
          const card = node(
            "article",
            null,
            "source-card" + (s.enabled ? "" : " paused"),
          );
          card.dataset.sourceId = s.id;
          const head = node("div", null, "card-head"),
            icon = node("span", icons[s.kind] || "◎", "source-icon");
          icon.setAttribute("aria-hidden", "true");
          const title = node("h3", s.name, "card-title source-drag");
          title.title = "拖曳到閱讀分類";
          enableSourceDrag(title, s);
          const rt = s.runtime || {};
          const healthLabel = rt.status === "running" ? "正在收集…" :
            rt.status === "error" ? "需要處理" :
            rt.status === "success" ? `上次新增 ${rt.new_count || 0} 篇` : "尚未收集";
          const identity = node("div", null, "source-identity");
          const path = categoryPath(readingCategories.find((c) => c.id === s.category_id));
          const state = s.enabled ? healthLabel : "已暫停";
          const meta = [labels[s.kind], path, state, s.pinned ? "★ 置頂" : ""].filter(Boolean);
          identity.append(title, node("div", meta.join(" · "), "source-meta" +
            (s.enabled && rt.status === "error" ? " problem" : "")));
          head.append(icon, identity);
          const link = node("a", s.url, "source-url");
          link.href = s.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          const tags = node("div", null, "tags");
          [
            labels[s.kind],
            categories[s.source],
            s.lang === "zh" ? "中文" : "英文 / 其他語言",
            ...(s.category_id ? [categoryPath(readingCategories.find((c) => c.id === s.category_id))] : []),
            ...(s.pinned ? ["★ 置頂"] : []),
          ].forEach((t) => tags.append(node("span", t, "tag")));
          const health = node(
              "div",
              null,
              "health" + (s.runtime?.status === "error" ? " problem" : ""),
            );
          health.append(
            node("span", "最後成功：" + timeLabel(rt.last_success_at)),
            node("div", rt.error || ""),
            node(
              "div",
              rt.filtered_count ? `上次篩除 ${rt.filtered_count} 篇` : "",
            ),
            node(
              "div",
              (s.schedule_hours ?? 24)
                ? `${schedulerEnabled ? "自動更新" : "排程未啟用，已儲存頻率"}：每 ${s.schedule_hours ?? 24} 小時`
                : "更新方式：手動",
            ),
          );
          const actions = node("div", null, "source-actions"),
            edit = node("button", "編輯", "button quiet"),
            toggle = node(
              "button",
              s.enabled ? "暫停追蹤" : "恢復追蹤",
              "button",
            );
          edit.onclick = () => openEdit(s);
          toggle.onclick = () => {
            menu.open = false;
            toggleSource(s, card);
          };
          const menu = node("details", null, "card-menu"),
            summary = node("summary", "⋯");
          summary.setAttribute("aria-label", "更多 " + s.name + " 的操作");
          const panel = node("div", null, "menu"),
            check = node("button", "檢查來源"),
            remove = node("button", "移除追蹤", "remove");
          check.onclick = () => checkSource(s, card);
          remove.onclick = () => {
            menu.open = false;
            removeSource = s;
            $("removeName").textContent = s.name;
            $("removeError").hidden = true;
            $("removeDialog").showModal();
            $("cancelRemove").focus();
          };
          const recent = node("div", null, "recent");
          const content = s.content || { events: [], total: 0, unread: 0 };
          recent.append(
            node(
              "span",
              content.total
                ? `${content.total} 篇內容 · ${content.unread} 篇未讀`
                : "還沒有內容，更新來源後會出現在這裡。",
              "hint",
            ),
          );
          content.events.forEach((e) => {
            const a = node("a", e.title);
            a.href = articleUrl(e.uid);
            recent.append(a);
          });
          if (content.total) {
            const all = node("button", "查看全部", "button quiet");
            all.onclick = () => openContent(s);
            recent.append(all);
          }
          const refresh = node("button", "立即更新", "button");
          refresh.disabled = !s.enabled || rt.status === "running";
          refresh.onclick = () => refreshSource(s, refresh);
          const pin = node(
            "button",
            s.pinned ? "★ 已置頂" : "☆ 置頂",
            "button quiet",
          );
          pin.setAttribute("aria-pressed", String(!!s.pinned));
          pin.onclick = async () => {
            cardBusy(card, true);
            try {
              await api("/api/tracking/" + s.id, {
                method: "PATCH",
                body: JSON.stringify({
                  revision: s.revision,
                  pinned: !s.pinned,
                }),
              });
              await load();
            } catch (e) {
              pageMessage(e.message);
              cardBusy(card, false);
            }
          };
          panel.append(toggle, pin, check, remove);
          menu.append(summary, panel);
          actions.append(edit, refresh, menu);
          const row = node("div", null, "source-row");
          row.append(head, actions);
          const details = node("details", null, "source-details");
          details.open = expandedSources.has(s.id);
          details.ontoggle = () => {
            if (details.isConnected) {
              if (details.open) expandedSources.add(s.id);
              else expandedSources.delete(s.id);
            }
          };
          details.append(node("summary", "來源詳情"), link, tags, health, recent);
          card.append(row, details);
          $("sourceList").append(card);
        });
      }
      $("sourceSearch").oninput = render;
      $("kindFilter").onchange = render;
      $("statusFilter").onchange = render;
