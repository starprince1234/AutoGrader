import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, fireEvent } from "@testing-library/react";
import { renderWithProviders } from "../../testing/renderWithProviders";
import { binaryResponse, installFetchStub, type FetchStub } from "../../testing/httpBoundary";
import { questionPublic } from "../../testing/contractFixtures";
import { SafeMarkdown } from "./SafeMarkdown";

let stub: FetchStub | null = null;

afterEach(() => {
  stub?.restore();
  stub = null;
  vi.restoreAllMocks();
});

function renderStem(source: string) {
  return renderWithProviders(<SafeMarkdown source={source} />);
}

describe("富文本渲染（RQ-B-1-40）", () => {
  it("渲染加粗、列表、行内代码、代码块、表格与受控图片", () => {
    const { container } = renderStem(
      [
        "# 题目",
        "",
        "含 **粗体** 与 `code`。",
        "",
        "- 项目一",
        "",
        "```python",
        "print(1)",
        "```",
        "",
        "| 列 | 值 |",
        "| --- | --- |",
        "| a | b |",
        "",
        "![图示](/api/v1/questions/1/stem.png)",
      ].join("\n"),
    );

    expect(screen.getByText("粗体")).toBeInTheDocument();
    expect(container.querySelector("strong")).not.toBeNull();
    expect(container.querySelector("ul li")?.textContent).toBe("项目一");
    expect(container.querySelector("pre code")?.textContent).toBe("print(1)");
    expect(container.querySelectorAll("table th")).toHaveLength(2);
    const image = container.querySelector("img");
    expect(image).not.toBeNull();
    expect(image?.getAttribute("src")).toBe("/api/v1/questions/1/stem.png");
    expect(image?.getAttribute("referrerpolicy")).toBe("no-referrer");
  });

  it("题干里的脚本与内联事件不会变成可执行内容", () => {
    const payload =
      '<script>window.__xss = 1; alert(1)</script><img src=x onerror="window.__xss=2">';
    const { container } = renderStem(payload);

    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelectorAll("[onerror]")).toHaveLength(0);
    expect((globalThis as { __xss?: number }).__xss).toBeUndefined();
    // 原始文本被当作文字保留下来（可审计），而不是被静默吞掉
    expect(container.textContent).toContain("<script>");
  });

  it("javascript: 链接被拦截，渲染为不可点击的文本", () => {
    const { container } = renderStem("[点我](javascript:alert(1))");
    expect(container.querySelector("a")).toBeNull();
    expect(screen.getByTestId("blocked-link")).toHaveTextContent("点我");
  });

  it("外部主机图片被拦截，只展示明确的阻塞提示", () => {
    renderStem("![外链](https://evil.example/x.png)");
    expect(screen.getByTestId("blocked-image")).toBeInTheDocument();
  });

  it("受控 URL 下图片加载失败时给出契约缺口提示（不伪装成正常图片）", () => {
    renderStem("![缺图](/api/v1/questions/1/missing.png)");
    fireEvent.error(screen.getByRole("img"));
    expect(screen.getByTestId("unavailable-image")).toBeInTheDocument();
  });

  it("公开 DTO 的整洁性不依赖渲染层：渲染器只接受 stem_markdown 字符串", () => {
    const question = questionPublic();
    const { container } = renderStem(question.stem_markdown);
    // 夹具里的题干含行内代码与标题，且不含任何受保护内容
    expect(container.querySelector("h1")?.textContent).toBe("统计文件行数");
    expect(container.textContent).not.toContain("print(3)");
  });

  it("渲染行内与块级 KaTeX 公式，且下标不被拆成 <em>", () => {
    const { container } = renderStem(
      [
        "已知 $a_1 + a_2$ 与 \\(E = mc^2\\)。",
        "",
        "$$",
        "\\sum_{i=1}^{n} i = \\frac{n(n+1)}{2}",
        "$$",
        "",
        "\\[x^2 + y^2 = z^2\\]",
      ].join("\n"),
    );

    const inlineNodes = screen.getAllByTestId("math-inline");
    expect(inlineNodes).toHaveLength(2);
    expect(inlineNodes[0].querySelector(".katex")).not.toBeNull();
    expect(inlineNodes[1].querySelector(".katex")).not.toBeNull();
    expect(container.querySelector("em")).toBeNull();

    const blockNodes = screen.getAllByTestId("math-block");
    expect(blockNodes).toHaveLength(2);
    expect(blockNodes[0].querySelector(".katex-display")).not.toBeNull();
    expect(blockNodes[1].querySelector(".katex-display")).not.toBeNull();
  });

  it("代码片段与转义/货币美元符保持原文，不触发公式渲染", () => {
    const { container } = renderStem(
      [
        "查看 `$HOME` 和 `$1` 环境变量，价格 \\$100，区间 $5 到 $10。",
        "",
        "```bash",
        "echo $HOME $1",
        "```",
      ].join("\n"),
    );

    expect(screen.queryByTestId("math-inline")).toBeNull();
    expect(screen.queryByTestId("math-block")).toBeNull();
    expect(container.querySelector(".katex")).toBeNull();
    expect(container.querySelector("code")?.textContent).toBe("$HOME");
    expect(container.querySelector("pre code")?.textContent).toBe("echo $HOME $1");
    expect(container.textContent).toContain("价格 $100，区间 $5 到 $10");
  });

  it("畸形 LaTeX 不会抛出异常并优雅降级渲染", () => {
    const { container } = renderStem("测试 $\\frac{1$\n\n$$\\unknowncommand{x}$$");
    expect(screen.getByTestId("math-inline")).toBeInTheDocument();
    expect(screen.getByTestId("math-block")).toBeInTheDocument();
    expect(container.querySelector(".katex-error")).not.toBeNull();
  });

  it("KaTeX 启用 trust: false 阻止 \\href javascript: 与危险样式注入", () => {
    const { container } = renderStem(
      "测试 $\\href{javascript:alert(1)}{click}$ 与 $\\htmlStyle{color:red}{x}$",
    );
    expect(container.querySelector('a[href^="javascript:"]')).toBeNull();
    expect(container.querySelector("a")).toBeNull();
    expect(screen.getAllByTestId("math-inline")).toHaveLength(2);
  });

  it("D2：受控题目图形资源（stem-asset）带令牌加载并渲染在 .stem 容器内", async () => {
    const qid = "00000000-0000-4000-8000-0000000000c1";
    const aid = "00000000-0000-4000-8000-0000000000c2";
    const createObjectURL = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:stem-asset-1");
    const revokeObjectURL = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    stub = installFetchStub([
      {
        path: `/api/v1/questions/${qid}/assets/${aid}`,
        respond: () =>
          binaryResponse({
            body: "PNG",
            contentType: "image/png",
            filename: "example.png",
          }),
      },
    ]);

    const { unmount } = renderStem(`![示例图](/api/v1/questions/${qid}/assets/${aid})`);
    const img = await screen.findByTestId("stem-asset");
    expect(img).toHaveAttribute("src", "blob:stem-asset-1");
    expect(img).toHaveAttribute("alt", "示例图");
    expect(img.closest(".stem")).not.toBeNull();
    expect(createObjectURL).toHaveBeenCalledTimes(1);

    unmount();
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:stem-asset-1");
  });
});
