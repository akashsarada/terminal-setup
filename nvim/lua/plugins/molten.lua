-- Plugin: molten.nvim + jupytext.nvim + NotebookNavigator.nvim
-- Description: Interactive Jupyter execution in Neovim with zero buffer corruption,
--              native LSP compatibility, and automatic .ipynb <-> .py percent conversion.

-- Bypass NotebookNavigator's run_all_cells / run_cells_below, which omit cell_marker for molten.
local function run_molten_cells(from_cursor)
  local ok, kernels = pcall(vim.fn.MoltenRunningKernels, true)
  if not ok or type(kernels) ~= "table" or #kernels == 0 then
    vim.cmd("MoltenInit")
    return
  end

  local lines = vim.api.nvim_buf_get_lines(0, 0, -1, false)
  local total = #lines
  if total == 0 then
    return
  end

  local cursor_line = from_cursor and vim.api.nvim_win_get_cursor(0)[1] or 1
  local cells = {}
  local cell_start = 1
  local is_code = true

  local function flush_cell(cell_end)
    if not is_code or cell_end < cell_start then
      return
    end
    local s, e = cell_start, cell_end
    while s <= e and lines[s]:match("^%s*$") do
      s = s + 1
    end
    while e >= s and lines[e]:match("^%s*$") do
      e = e - 1
    end
    if s > e or e < cursor_line then
      return
    end
    for i = s, e do
      if not lines[i]:match("^%s*$") and not lines[i]:match("^%s*#") then
        table.insert(cells, { start_line = s, end_line = e })
        return
      end
    end
  end

  for i, line in ipairs(lines) do
    if line:match("^# %%%%") then
      flush_cell(i - 1)
      cell_start = i + 1
      is_code = not (line:match("%[markdown%]") or line:match("%[raw%]"))
    end
  end
  flush_cell(total)

  for _, cell in ipairs(cells) do
    local end_col = #lines[cell.end_line] + 1
    vim.fn.MoltenEvaluateRange(cell.start_line, cell.end_line, 1, end_col)
  end
end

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
    lazy = false,
    build = ":UpdateRemotePlugins",
    init = function()
      vim.g.molten_image_provider = "none"
      vim.g.molten_output_win_max_height = 20
      vim.g.molten_auto_open_output = false
      vim.g.molten_wrap_output = true
      vim.g.molten_virt_text_output = true
      vim.g.molten_virt_lines_off_by_1 = true

      local runtime_dir = vim.fn.expand("~/.local/share/jupyter/runtime")
      if vim.fn.isdirectory(runtime_dir) == 0 then
        vim.fn.mkdir(runtime_dir, "p")
      end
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
          run_molten_cells(false)
        end,
        desc = "Notebook: Run all cells",
      },
      {
        "<leader>nB",
        function()
          run_molten_cells(true)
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
