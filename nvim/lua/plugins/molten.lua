-- Plugin: molten.nvim + jupytext.nvim + NotebookNavigator.nvim
-- Description: Interactive Jupyter execution in Neovim with zero buffer corruption,
--              native LSP compatibility, and automatic .ipynb <-> .py percent conversion.

return {
  {
    "goerz/jupytext.nvim",
    version = "0.2.0",
    lazy = false,
    opts = {
      format = "py:percent",
      update = true,
      autosync = true,
      async_write = false,
      filetype = function(ipynb_file, format, metadata)
        if metadata and metadata.kernelspec and metadata.kernelspec.language then
          return metadata.kernelspec.language
        end
        return "python"
      end,
    },
  },

  {
    "benlubas/molten-nvim",
    version = "^1.0.0",
    build = ":UpdateRemotePlugins",
    cmd = {
      "MoltenInit",
      "MoltenDeinit",
      "MoltenInterrupt",
      "MoltenRestart",
      "MoltenEvaluateOperator",
      "MoltenEvaluateLine",
      "MoltenEvaluateVisual",
      "MoltenReevaluateCell",
      "MoltenEnterOutput",
      "MoltenHideOutput",
      "MoltenDelete",
    },
    init = function()
      vim.g.molten_image_provider = "none"
      vim.g.molten_output_win_max_height = 20
      vim.g.molten_auto_open_output = false
      vim.g.molten_wrap_output = true
      vim.g.molten_virt_text_output = true
      vim.g.molten_virt_lines_off_by_1 = true
    end,
  },

  {
    "GCBallesteros/NotebookNavigator.nvim",
    dependencies = {
      "benlubas/molten-nvim",
    },
    event = "VeryLazy",
    opts = {
      activate_hydra_keys = nil,
      repl_provider = "molten",
      syntax_highlight = true,
    },
    keys = {
      {
        "<leader>ns",
        "<cmd>MoltenInit<cr>",
        desc = "Notebook: Start / init kernel",
      },
      {
        "<leader>nS",
        "<cmd>MoltenDeinit<cr>",
        desc = "Notebook: Stop kernel",
      },
      {
        "<leader>nx",
        "<cmd>MoltenRestart<cr>",
        desc = "Notebook: Restart kernel",
      },
      {
        "<leader>ni",
        "<cmd>MoltenInterrupt<cr>",
        desc = "Notebook: Interrupt kernel",
      },
      {
        "<leader>no",
        "<cmd>MoltenEnterOutput<cr>",
        desc = "Notebook: View output window",
      },
      {
        "<leader>nc",
        "<cmd>MoltenHideOutput<cr>",
        desc = "Notebook: Hide / clear output",
      },
      {
        "<leader>nd",
        "<cmd>MoltenDelete<cr>",
        desc = "Notebook: Delete cell output",
      },
      {
        "<leader>nr",
        function()
          require("notebook-navigator").run_and_move()
        end,
        desc = "Notebook: Run cell + advance",
      },
      {
        "<S-CR>",
        function()
          require("notebook-navigator").run_and_move()
        end,
        desc = "Notebook: Run cell + advance",
      },
      {
        "<C-CR>",
        function()
          require("notebook-navigator").run_cell()
        end,
        desc = "Notebook: Run cell",
      },
      {
        "<leader>nR",
        function()
          require("notebook-navigator").run_all_cells()
        end,
        desc = "Notebook: Run all cells",
      },
      {
        "<leader>nB",
        function()
          require("notebook-navigator").run_cells_below()
        end,
        desc = "Notebook: Run cells below",
      },
      {
        "<leader>na",
        function()
          require("notebook-navigator").add_cell_above()
        end,
        desc = "Notebook: Add cell above",
      },
      {
        "<leader>nb",
        function()
          require("notebook-navigator").add_cell_below()
        end,
        desc = "Notebook: Add cell below",
      },
      {
        "<leader>nj",
        function()
          require("notebook-navigator").move_cell("d")
        end,
        desc = "Notebook: Move cell down",
      },
      {
        "]h",
        function()
          require("notebook-navigator").move_cell("d")
        end,
        desc = "Notebook: Next cell",
      },
      {
        "<leader>nk",
        function()
          require("notebook-navigator").move_cell("u")
        end,
        desc = "Notebook: Move cell up",
      },
      {
        "[h",
        function()
          require("notebook-navigator").move_cell("u")
        end,
        desc = "Notebook: Previous cell",
      },
      {
        "<leader>nr",
        ":<C-u>MoltenEvaluateVisual<cr>gv",
        mode = "v",
        desc = "Notebook: Evaluate selection",
      },
    },
  },
}
