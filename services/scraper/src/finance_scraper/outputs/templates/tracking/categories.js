      function categoryPath(category) {
        const parent = readingCategories.find((item) => item.id === category?.parent_id);
        return parent ? parent.name + " / " + category.name : category?.name || "";
      }
      function categoryOptions(select, entries, previous) {
        select.replaceChildren(...entries.map(([value, label]) => {
          const option = node("option", label);
          option.value = value;
          return option;
        }));
        if ([...select.options].some((option) => option.value === previous)) select.value = previous;
      }
      function syncGroups() {
        const groups = readingCategories.map((category) => [category.id, categoryPath(category)])
          .sort((a, b) => a[1].localeCompare(b[1], "zh-TW"));
        if (!["all", "none", ...groups.map(([id]) => id)].includes(selectedCategory)) selectedCategory = "all";
        categoryOptions($("sourceGroup"), [["", "未分類"], ...groups], $("sourceGroup").value);
      }
      function filterByCategory(id) {
        selectedCategory = id;
        render();
        for (const button of $("categoryTree").querySelectorAll("[data-category-filter]")) {
          button.setAttribute("aria-pressed", String(button.dataset.categoryFilter === id));
        }
      }
      function enableSourceDrag(element, source) {
        element.draggable = true;
        element.addEventListener("dragstart", (event) => {
          draggedSource = source;
          event.dataTransfer.setData("application/x-reading-source", source.id);
          event.dataTransfer.effectAllowed = "move";
        });
        element.addEventListener("dragend", () => {
          draggedSource = null;
          document.querySelectorAll(".drop-target").forEach((target) => target.classList.remove("drop-target"));
        });
      }
      async function moveSource(source, categoryId) {
        if ((source.category_id || null) === categoryId) return;
        try {
          await api("/api/tracking/" + source.id, {
            method: "PATCH",
            body: JSON.stringify({ revision: source.revision, category_id: categoryId }),
          });
          await load();
          toast("已移動「" + source.name + "」。");
        } catch (e) {
          pageMessage(e.message);
          await load();
        }
      }
      function openCategoryEditor(category = null, parentId = null) {
        categoryEdit = { category, parentId };
        $("categoryDialogTitle").textContent = category ? "重新命名分類" : parentId ? "新增子分類" : "新增主分類";
        $("categoryName").value = category?.name || "";
        $("categoryError").hidden = true;
        $("categoryDialog").showModal();
      }
      $("addReadingCategory").onclick = () => openCategoryEditor();
      $("cancelCategory").onclick = () => $("categoryDialog").close();
      $("categoryForm").onsubmit = async (event) => {
        event.preventDefault();
        const { category, parentId } = categoryEdit;
        const name = $("categoryName").value.trim();
        if (!name) {
          $("categoryError").textContent = "請輸入分類名稱。";
          $("categoryError").hidden = false;
          return;
        }
        const save = $("saveCategory");
        save.disabled = true;
        try {
          await api("/api/reading-categories" + (category ? "/" + category.id : ""), {
            method: category ? "PATCH" : "POST",
            body: JSON.stringify(category ? { name } : { name, parent_id: parentId }),
          });
          $("categoryDialog").close();
          await load();
          toast("分類已儲存。");
        } catch (e) {
          $("categoryError").textContent = e.message;
          $("categoryError").hidden = false;
        } finally {
          save.disabled = false;
        }
      };
      async function removeCategory(category) {
        const warning = category.parent_id ? "來源會移到未分類。" : "子分類會一併移除，來源會移到未分類。";
        if (!confirm("刪除「" + category.name + "」？" + warning + "已收集內容會保留。")) return;
        try {
          await api("/api/reading-categories/" + category.id, { method: "DELETE" });
          await load();
          toast("分類已刪除。");
        } catch (e) { pageMessage(e.message); }
      }
      function categoryButton(label, filter, count) {
        const button = node("button", null, "category-name");
        button.dataset.categoryFilter = filter;
        button.setAttribute("aria-label", label + " · " + count);
        button.setAttribute("aria-pressed", String(selectedCategory === filter));
        button.append(node("span", label, "category-label"), node("span", count, "category-count"));
        button.onclick = () => filterByCategory(filter);
        return button;
      }
      document.addEventListener("click", (event) => {
        document.querySelectorAll(".card-menu[open]").forEach((menu) => {
          if (!menu.contains(event.target)) menu.open = false;
        });
      });
      function renderCategories() {
        function row(category) {
          const id = category?.id || null;
          const filter = id || "none";
          const children = new Set(readingCategories.filter((item) => item.parent_id === id).map((item) => item.id));
          const count = sources.filter((source) =>
            (source.category_id || null) === id || (id && children.has(source.category_id))
          ).length;
          const element = node("div", null, "category-row" + (category?.parent_id ? " child" : ""));
          element.dataset.dropCategory = id || "";
          element.append(categoryButton(category?.name || "未分類", filter, count));
          if (category) {
            const menu = node("details", null, "card-menu");
            const summary = node("summary", "⋯");
            summary.setAttribute("aria-label", "分類操作 " + category.name);
            const panel = node("div", null, "menu");
            const rename = node("button", "重新命名");
            rename.setAttribute("aria-label", "重新命名 " + category.name);
            rename.onclick = () => {
              menu.open = false;
              openCategoryEditor(category);
            };
            const remove = node("button", "刪除分類", "remove");
            remove.setAttribute("aria-label", "刪除分類 " + category.name);
            remove.onclick = () => {
              menu.open = false;
              removeCategory(category);
            };
            if (!category.parent_id) {
              const addChild = node("button", "＋ 子分類");
              addChild.onclick = () => {
                menu.open = false;
                openCategoryEditor(null, id);
              };
              panel.append(addChild);
            }
            panel.append(rename, remove);
            menu.append(summary, panel);
            element.append(menu);
          }
          element.ondragover = (event) => {
            if (!draggedSource) return;
            event.preventDefault();
            event.dataTransfer.dropEffect = "move";
            element.classList.add("drop-target");
          };
          element.ondragleave = (event) => {
            if (!element.contains(event.relatedTarget)) element.classList.remove("drop-target");
          };
          element.ondrop = (event) => {
            event.preventDefault();
            element.classList.remove("drop-target");
            if (draggedSource && event.dataTransfer.getData("application/x-reading-source") === draggedSource.id) {
              moveSource(draggedSource, id);
            }
          };
          return element;
        }
        const tree = $("categoryTree");
        tree.replaceChildren(categoryButton("所有分類", "all", sources.length));
        for (const root of readingCategories.filter((category) => !category.parent_id)) {
          const group = node("div", null, "category-group");
          group.append(row(root));
          for (const child of readingCategories.filter((category) => category.parent_id === root.id)) group.append(row(child));
          tree.append(group);
        }
        const unassigned = node("div", null, "category-group");
        unassigned.append(row(null));
        tree.append(unassigned);
      }
      document.querySelectorAll("[data-view]").forEach(
        (b) =>
          (b.onclick = () => {
            currentView = b.dataset.view;
            $("statusFilter").value = "all";
            document
              .querySelectorAll("[data-view]")
              .forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
            render();
          }),
      );
