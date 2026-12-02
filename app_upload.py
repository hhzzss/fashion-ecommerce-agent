"""保留 TXT 上传，只有点击导入后才调用 Embedding。"""
import streamlit as st

st.title("知识库更新服务")
st.caption("目前只支持 TXT。导入需要 DASHSCOPE_API_KEY；离线演示读取 assets 中的示例 TXT。")
upload = st.file_uploader("请选择 TXT 文件", type=["txt"])
if upload is not None:
    st.write(f"文件：{upload.name}，大小：{upload.size / 1024:.2f} KB")
    if upload.size > 2 * 1024 * 1024:
        st.error("请上传不超过 2 MB 的 TXT。")
        st.stop()
    raw = upload.getvalue()
    text = None
    encodings = ["utf-16", "utf-8-sig", "gb18030"] if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "gb18030"]
    for encoding in encodings:
        try:
            text = raw.decode(encoding)
            break
        except UnicodeError:
            continue
    if text is None or "\x00" in text:
        st.error("无法识别文本编码，请另存为 UTF-8 TXT。")
        st.stop()
    st.text_area("内容预览", text[:3000], height=200, disabled=True)
    if st.button("导入知识库", type="primary"):
        try:
            from knowledge_base import KnowledgeBaseService
            with st.spinner("文本切分并写入 Chroma…"):
                result = KnowledgeBaseService().upload_by_str(text, upload.name)
            st.success(result)
        except Exception:
            st.error("导入失败，请检查 API Key、网络和向量库配置；未完成的内容可重试导入。")
