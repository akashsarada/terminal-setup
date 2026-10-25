-- Plugin: kitehost.nvim (formerly live-server.nvim)
-- Description: Pure-Lua local web server with SSE live-reload for HTML, CSS, and JS.
-- Keybinds: <leader>lp (Start preview), <leader>ls (Stop preview), <leader>lo (Open in browser), <leader>li (Status)

return {
  "selimacerbas/kitehost.nvim",
  cmd = { "KiteHost", "LiveServerStart", "LiveServerStop", "LiveServerOpen", "LiveServerStatus" },
  ft = { "html", "htmldjango", "css", "javascript", "typescript" },
  keys = {
    {
      "<leader>lp",
      "<cmd>KiteHost start<cr>",
      desc = "KiteHost: Start Preview",
      ft = { "html", "htmldjango" },
    },
    {
      "<leader>ls",
      "<cmd>KiteHost stop<cr>",
      desc = "KiteHost: Stop Preview",
      ft = { "html", "htmldjango" },
    },
    {
      "<leader>lo",
      "<cmd>KiteHost open<cr>",
      desc = "KiteHost: Open in Browser",
    },
    {
      "<leader>li",
      "<cmd>KiteHost status<cr>",
      desc = "KiteHost: Server Status",
    },
  },
  opts = {
    default_port = 8000,
    open_on_start = true,
  },
  config = function(_, opts)
    require("kitehost").setup(opts)
  end,
}
