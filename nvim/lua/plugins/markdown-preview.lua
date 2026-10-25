-- Plugin: mdkite.nvim (formerly markdown-preview.nvim)
-- Description: Zero-dependency live markdown preview in default browser with first-class interactive Mermaid diagrams and LaTeX support.
-- Keybinds: <leader>mp (Preview), <leader>ms (Stop preview), <leader>mr (Refresh preview)

return {
  "selimacerbas/mdkite.nvim",
  dependencies = { "selimacerbas/kitehost.nvim" },
  cmd = { "MdKite", "MarkdownPreview", "MarkdownPreviewStop", "MarkdownPreviewRefresh" },
  ft = { "markdown", "mermaid" },
  keys = {
    {
      "<leader>mp",
      "<cmd>MdKite start<cr>",
      desc = "Markdown: Live Preview (Mermaid/Math)",
      ft = { "markdown", "mermaid" },
    },
    {
      "<leader>ms",
      "<cmd>MdKite stop<cr>",
      desc = "Markdown: Stop Preview",
      ft = { "markdown", "mermaid" },
    },
    {
      "<leader>mr",
      "<cmd>MdKite refresh<cr>",
      desc = "Markdown: Refresh Preview",
      ft = { "markdown", "mermaid" },
    },
  },
  opts = {
    instance_mode = "takeover",
    port = 0,
    open_browser = true,
    default_theme = "dark",
    debounce_ms = 300,
    browser = vim.fn.has("wsl") == 1 and { "cmd.exe", "/c", "start", '""' } or nil,
  },
  config = function(_, opts)
    require("mdkite").setup(opts)
  end,
}
