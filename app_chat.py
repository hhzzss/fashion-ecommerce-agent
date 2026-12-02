from uuid import uuid4

import streamlit as st

import config_data as config
from agent import AgentService
from file_history_store import get_history
from qwen_client import ModelError

st.set_page_config(page_title="服装电商 Agent", page_icon="🛍️", layout="wide")
st.title("服装电商售后与导购 Agent")
st.caption("查询订单与商品 · 售后判断 · 洗护与搭配建议")

with st.sidebar:
    model_label = config.apikl_model if config.llm_provider == "apikl" else config.chat_model_name
    search_label = "Chroma" if config.use_vector_search else "本地文本检索"
    label = st.selectbox("运行模式", ["离线演示（固定工作流）", f"真实 Agent（{model_label} + {search_label}）"],
                         index=1 if config.agent_mode == "llm" else 0)
    mode = "demo" if label.startswith("离线") else "llm"
    if mode == "demo":
        st.info("离线模式使用固定流程和本地文本检索，不调用大模型。")
    else:
        st.caption("模型自主选择工具；需要配置 API Key，按供应商计费。")
    if st.button("新建会话"):
        st.session_state["session_id"] = uuid4().hex
        st.session_state.pop("latest_result", None)
    st.session_state.setdefault("session_id", uuid4().hex)
    debug = st.toggle("开发者调试", value=False, help="显示工具名称、参数、原始返回结果和耗时，供学习与排查问题使用。")
    if debug:
        st.code(st.session_state["session_id"], language=None)
    st.caption("演示订单：A1001 超期羊毛衫；A1002 期限内；A1003 未签收；A1004 定制；A1005 状态未知。")
    st.markdown("试问：帮我查订单 A1001，这件衣服能不能退？如果不能退，应该怎么清洗？")

session_id = st.session_state["session_id"]
try:
    messages = get_history(session_id).messages
except ValueError as exc:
    st.error(str(exc))
    st.stop()
for item in messages:
    if item.type in {"human", "ai"}:
        st.chat_message("user" if item.type == "human" else "assistant").write(item.content)

prompt = st.chat_input("输入订单号、商品号或服装问题", max_chars=4000)
if prompt:
    st.chat_message("user").write(prompt)
    with st.chat_message("assistant"):
        text = st.empty()
        tools = st.status("正在查询…", expanded=debug)
        output = ""
        try:
            service = AgentService(mode=mode)
            for event in service.stream(prompt, session_id):
                if event["type"] == "token":
                    output += event["content"]
                    text.markdown(output)
                elif event["type"] == "tool_start":
                    if debug:
                        tools.write("调用 " + event["tool"])
                elif event["type"] == "tool_result":
                    if debug:
                        tools.write({"工具": event["tool"], "参数": event["arguments"], "耗时ms": event["latency_ms"]})
                        tools.json(event["result"], expanded=False)
                elif event["type"] == "done":
                    st.session_state["latest_result"] = event
                    completion_label = f"完成，{len(event['trace'])} 次工具调用，{event['latency_ms']} ms" if debug else "查询完成"
                    tools.update(label=completion_label, state="complete", expanded=False)
        except (ModelError, ValueError) as exc:
            tools.update(label="本轮未保存", state="error")
            st.error(str(exc))
        finally:
            if "service" in locals():
                service.database.engine.dispose()

if debug and "latest_result" in st.session_state:
    with st.expander("最近一次调用的来源与执行记录"):
        st.json(st.session_state["latest_result"], expanded=False)
