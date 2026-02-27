/**
 * Auto-confirm "Create New Chat" modal when switching coin tabs.
 *
 * Chainlit shows a confirmation dialog every time the user switches
 * chat profiles (coin tabs). Since we preserve per-coin context in
 * the backend, this dialog is unnecessary and disruptive.
 *
 * This script uses a MutationObserver to detect the dialog and
 * automatically clicks the "Confirm" button.
 */
(function () {
  "use strict";

  function autoConfirmNewChatDialog(node) {
    if (node.nodeType !== Node.ELEMENT_NODE) return;

    // MUI Dialog containers
    var dialogs = node.matches('[role="dialog"]')
      ? [node]
      : Array.from(node.querySelectorAll('[role="dialog"]'));

    dialogs.forEach(function (dialog) {
      var text = dialog.textContent || "";

      // Match the "Create New Chat" / "New Chat" confirmation dialog
      if (
        text.indexOf("New Chat") !== -1 ||
        text.indexOf("new chat") !== -1 ||
        text.indexOf("clear your current") !== -1 ||
        text.indexOf("clear the current") !== -1
      ) {
        // Find the confirm button (typically the last or primary button)
        var buttons = dialog.querySelectorAll("button");
        for (var i = 0; i < buttons.length; i++) {
          var label = (buttons[i].textContent || "").trim().toLowerCase();
          if (
            label === "confirm" ||
            label === "ok" ||
            label === "yes" ||
            label === "continue"
          ) {
            buttons[i].click();
            return;
          }
        }
      }
    });
  }

  var observer = new MutationObserver(function (mutations) {
    mutations.forEach(function (mutation) {
      mutation.addedNodes.forEach(autoConfirmNewChatDialog);
    });
  });

  observer.observe(document.body, { childList: true, subtree: true });
})();
