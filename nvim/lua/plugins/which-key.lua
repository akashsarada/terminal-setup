-- Plugin: which-key.nvim
-- Description: Displays pending keybindings in a popup on leader press.

return {
  "folke/which-key.nvim",
  event = "VeryLazy",
  config = function()
    local wk = require("which-key")
    wk.setup({
      preset = "modern",
      delay = 400,
    })

    wk.add({
      { "<leader>a",  group = "aerial/outline" },
      { "<leader>h",  group = "harpoon" },
      { "<leader>l",  group = "language/live" },
      { "<leader>c",  group = "cmake" },
      { "<leader>d",  group = "debug" },
      { "<leader>f",  group = "find" },
      { "<leader>g",  group = "git/goto" },
      { "<leader>j",  desc  = "Split/Join toggle" },
      { "<leader>n",  group = "notebook" },
      { "<leader>na", desc = "Notebook: Add cell above" },
      { "<leader>nb", desc = "Notebook: Add cell below" },
      { "<leader>nB", desc = "Notebook: Run cells below" },
      { "<leader>nc", desc = "Notebook: Hide / clear output" },
      { "<leader>nd", desc = "Notebook: Delete cell output" },
      { "<leader>ni", desc = "Notebook: Interrupt kernel" },
      { "<leader>nj", desc = "Notebook: Move cell down" },
      { "<leader>nk", desc = "Notebook: Move cell up" },
      { "<leader>no", desc = "Notebook: View output window" },
      { "<leader>nr", desc = "Notebook: Run cell + advance" },
      { "<leader>nR", desc = "Notebook: Run all cells" },
      { "<leader>ns", desc = "Notebook: Start / init kernel" },
      { "<leader>nS", desc = "Notebook: Stop kernel" },
      { "<leader>nx", desc = "Notebook: Restart kernel" },
      { "<leader>q",  group = "session" },
      { "<leader>r",  group = "rename" },
      { "<leader>R",  group = "remote-sshfs" },
      { "<leader>s",  group = "search/swap" },
      { "<leader>t",  group = "test/terminal" },
      { "<leader>m",  group = "markdown" },

      { "<leader>x",  group = "trouble" },
      { "<leader>D",  desc  = "Type definition" },

      { "<leader>ih", desc  = "Toggle inlay hints" },
      { "]",          group = "next" },
      { "[",          group = "prev" },
      { "g",          group = "goto/preview" },
      { "z",          group = "fold" },
    })
  end,
}
