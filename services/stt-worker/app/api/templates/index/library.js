      function publicLink(config, port) {
        try {
          const url = config
            ? new URL(config, location.href)
            : new URL(location.origin);
          if (!config) {
            url.port = port;
            url.pathname = "/";
          }
          if (!["http:", "https:"].includes(url.protocol)) return null;
          return url.href;
        } catch {
          return null;
        }
      }
      const financeLink = publicLink(
        $("financeLink").dataset.url,
        $("financeLink").dataset.port,
      );
      if (financeLink) $("financeLink").href = financeLink;
      else $("financeLink").hidden = true;

      let libraryPage = 1,
        libraryTotal = 0,
        jobsQueryVersion = 0,
        libraryQuery = "",
        libraryTimer,
        editJobId = null;
      function usesLibrary() {
        return (
          $("jobScope").value === "all" ||
          $("favoriteOnly").checked ||
          $("tagFilter").value.trim()
        );
      }
      function changeLibrary() {
        libraryPage = 1;
        saveWorkspace();
        renderJobs();
      }
      $("jobScope").onchange = changeLibrary;
      $("favoriteOnly").onchange = changeLibrary;
      $("tagFilter").oninput = () => {
        clearTimeout(libraryTimer);
        libraryTimer = setTimeout(changeLibrary, 250);
      };
      $("previousJobs").onclick = () => {
        if (libraryPage > 1) {
          libraryPage--;
          renderJobs();
        }
      };
      $("nextJobs").onclick = () => {
        libraryPage++;
        renderJobs();
      };
      function editJob(j) {
        editJobId = j.id;
        $("jobTitleEdit").value = j.topic || "";
        $("jobTagsEdit").value = (j.tags || []).join(", ");
        $("jobEditStatus").textContent = "";
        $("jobEditDialog").showModal();
      }
      $("jobEditForm").onsubmit = async (e) => {
        e.preventDefault();
        const button = $("saveJobEdit");
        button.disabled = true;
        try {
          await api("/job/" + encodeURIComponent(editJobId) + "/library", {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              topic: $("jobTitleEdit").value,
              tags: $("jobTagsEdit")
                .value.split(/[,，]/)
                .map((t) => t.trim())
                .filter(Boolean),
            }),
          });
          $("jobEditDialog").close();
          await renderJobs();
          if (activeJob === editJobId) pollJob(activeJob);
        } catch (err) {
          $("jobEditStatus").textContent = err.message;
        } finally {
          button.disabled = false;
        }
      };
      $("cancelJobEdit").onclick = () => $("jobEditDialog").close();
      let noteView = "current",
        editingNoteVersion = null;
