      async function load(more = false) {
        const epoch = ++version;
        clearTimeout(noteTimer);
        noteVersion++;
        loading = true;
        $("articleList").setAttribute("aria-busy", "true");
        $("loadMore").disabled = true;
        if (!more) {
          offset = 0;
          items = [];
          $("articleList").replaceChildren(
            el("p", "正在整理待讀內容…", "loading"),
          );
        }
        try {
          const query = new URLSearchParams({
            view,
            group,
            projects: String(projects),
            offset: String(offset),
            saved_filter: savedFilter,
          });
          const data = await api("/api/briefing?" + query);
          if (epoch !== version) return;
          items.push(...data.items);
          offset = items.length;
          dailyProgress = data.progress;
          currentWeek = data.week_of;
          $("dailyProgress").hidden = !dailyProgress;
          if (dailyProgress)
            $("dailyProgress").textContent =
              `${dailyProgress.day} 固定清單 · 已讀 ${dailyProgress.read}／${dailyProgress.total} · 稍後 ${dailyProgress.later} · 略過 ${dailyProgress.skipped} · 已處理 ${dailyProgress.done}／${dailyProgress.total}`;
          $("pickCount").textContent = dailyProgress
            ? `${dailyProgress.done}／${dailyProgress.total}`
            : data.total;
          $("countLabel").textContent = dailyProgress ? "今日已處理" : "組內容";
          $("listHint").textContent =
            (view === "today"
              ? "相近報導已合併，每張卡片都有入選原因。"
              : `顯示 ${items.length} / ${data.total} 組內容。`) +
            (data.limited ? " 近期內容較多，完整清單可至閱讀工作台查看。" : "");
          $("loadMore").hidden = offset >= data.total;
          const selected = group;
          $("interestGroup").replaceChildren();
          for (const [value, label] of [
            ["", "全部興趣"],
            ...data.groups.map((g) => [g, g]),
          ]) {
            const o = el("option", label);
            o.value = value;
            $("interestGroup").append(o);
          }
          if (selected && !data.groups.includes(selected)) {
            const o = el("option", selected);
            o.value = selected;
            $("interestGroup").append(o);
          }
          $("interestGroup").value = selected;
          showPreferences(data.preferences);
          $("healthHint").textContent = data.needs_attention
            ? `${data.needs_attention} 個來源需要處理，可至來源管理查看。`
            : "";
          render();
          if (view === "today" && items.length) refreshNotes(true);
        } catch (e) {
          if (epoch !== version) return;
          const box = el("div", null, "empty");
          box.append(el("h2", "暫時無法載入待讀清單"), el("p", e.message));
          const retry = el("button", "重新載入", "button");
          retry.onclick = () => load();
          box.append(retry);
          $("articleList").replaceChildren(box);
          $("loadMore").hidden = true;
          $("listHint").textContent = "";
          $("pickCount").textContent = "—";
        } finally {
          if (epoch === version) {
            loading = false;
            $("articleList").setAttribute("aria-busy", "false");
            $("loadMore").disabled = false;
          }
        }
      }
      $("loadMore").onclick = () => {
        if (!loading) load(true);
      };
      function render() {
        const root = $("articleList");
        root.replaceChildren();
        if (!items.length) {
          const box = el("div", null, "empty");
          box.append(
            el(
              "h2",
              dailyProgress?.complete
                ? "今天完成了"
                : view === "later"
                  ? "還沒有稍後閱讀的內容"
                  : "目前沒有待讀內容",
            ),
            el(
              "p",
              dailyProgress?.complete
                ? "今天的清單已處理完畢，明天再來。想繼續讀，可切換近期未讀或稍後閱讀。"
                : group
                  ? "換個興趣分組看看。"
                  : view === "today"
                    ? "今天沒有符合條件的新內容。可以更新置頂來源、調整具體興趣，或到近期未讀看看其他內容。"
                    : "看到想讀的文章，按「稍後看」就能保存在這裡。",
            ),
          );
          const a = el("div", null, "actions");
          if (group) {
            const clear = el("button", "查看全部興趣", "button");
            clear.onclick = () => {
              group = "";
              syncUrl();
              load();
            };
            a.append(clear);
          }
          const manage = el("a", "管理追蹤來源", "button");
          manage.href = "/tracking/sources";
          a.append(manage);
          box.append(a);
          root.append(box);
          return;
        }
        items.forEach((item, index) => {
          const card = el("article", null, "article");
          card.dataset.uid = item.uid;
          const meta = el("div", null, "article-top");
          meta.append(
            el("span", String(index + 1).padStart(2, "0"), "order"),
            el("span", item.feed_name),
            el(
              "span",
              new Date(item.created_at).toLocaleDateString("zh-TW", {
                month: "numeric",
                day: "numeric",
              }),
            ),
          );
          const title = el("h2"),
            link = el("a", item.title);
          link.href = articleUrl(item.uid);
          title.append(link);
          const reasons = el("div");
          item.reasons.forEach((r) => reasons.append(el("span", r, "reason")));
          const excerpt = el("div", null, "excerpt");
          excerpt.append(
            el("p", item.excerpt_label, "excerpt-label"),
            el("p", item.excerpt),
          );
          const note = el("div", null, "chinese-note");
          note.dataset.noteUid = item.uid;
          if (item.reading_note?.status === "ready")
            paintReadyNote(note, item.reading_note);
          const actions = el("div", null, "actions");
          for (const [action, label, cls] of [
            ["read", "閱讀", "button primary"],
            ["later", item.later ? "已存稍後" : "稍後看", "button"],
            ["skip", "略過", "button quiet"],
          ]) {
            const b = el("button", label, cls);
            b.disabled = action === "later" && item.later;
            b.onclick = () => act(item, action, card);
            actions.append(b);
          }
          const feedback = el("div", null, "feedback-actions");
          for (const [action, label] of [
            ["follow", "追蹤這個主題"],
            ["less", "這類少一點"],
          ]) {
            const b = el("button", label, "text-button");
            b.onclick = () => openFeedback(item, action);
            feedback.append(b);
          }
          const reports = el("details", null, "reports");
          reports.append(
            el(
              "summary",
              item.reports.length > 1
                ? `展開 ${item.reports.length} 篇相近報導`
                : "查看原始報導",
            ),
          );
          for (const report of item.reports) {
            const a = el("a", report.feed_name + " · " + report.title);
            try {
              const u = new URL(report.url);
              if (["http:", "https:"].includes(u.protocol)) {
                a.href = u.href;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
              }
            } catch {}
            reports.append(a);
          }
          const plans = el("div", null, "reading-plans");
          for (const [i, plan] of (item.plans || []).entries()) {
            const row = el("div", null, "reading-plan");
            if (plan.note)
              row.append(el("p", "我的筆記：" + plan.note, "personal-note"));
            if (plan.week_of)
              row.append(
                el(
                  "p",
                  plan.week_of === currentWeek
                    ? plan.read
                      ? "本週計畫 · 已讀"
                      : "本週想讀"
                    : `先前計畫 · ${plan.week_of} 那週`,
                  "note",
                ),
              );
            if (i > 0 && !plan.note && !plan.week_of && view !== "later")
              continue;
            if (item.plans.length > 1 && view === "later")
              row.append(el("p", `同題收藏 ${i + 1}：${plan.title}`, "note"));
            const controls = el("div", null, "actions");
            const edit = el(
              "button",
              plan.note ? "編輯筆記" : "寫筆記",
              "text-button",
            );
            edit.onclick = () => openPlan(plan);
            controls.append(edit);
            const weekly = el(
              "button",
              plan.week_of === currentWeek ? "移出本週" : "本週想讀",
              "text-button",
            );
            weekly.onclick = () =>
              changePlan(
                plan,
                { this_week: plan.week_of !== currentWeek },
                weekly,
              );
            controls.append(weekly);
            if (view === "later") {
              const keep = el("button", "繼續保留", "text-button");
              keep.onclick = () => changePlan(plan, { action: "keep" }, keep);
              controls.append(keep);
              if (plan.later || plan.week_of) {
                const remove = el("button", "取消稍後", "text-button");
                remove.onclick = () =>
                  changePlan(plan, { action: "remove" }, remove);
                controls.append(remove);
              }
            }
            row.append(controls);
            plans.append(row);
          }
          card.append(
            meta,
            title,
            reasons,
            excerpt,
            note,
            actions,
            feedback,
            reports,
            plans,
          );
          root.append(card);
        });
      }
      let editingPlan = null,
        planBusy = false;
