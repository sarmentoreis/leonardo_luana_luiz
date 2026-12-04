import os
import ast
import httpx
import requests
from openai import AsyncOpenAI
from agents import function_tool, Agent, Runner, ModelSettings, OpenAIChatCompletionsModel, FunctionTool, set_tracing_disabled, Tool
from models import PredictRequestDTO,  PredictFullResponseDTO

set_tracing_disabled(True)

instructions = """
Você é um agente de atendimento ao cliente.

Analise a mensagem do usuário e escolha EXATAMENTE UMA ferramenta:
- Se o usuário pedir para buscar, consultar ou ver uma predição pelo ID (ex: "buscar predição 5", "consultar id 3"), chame APENAS a ferramenta buscar_predicao passando o número do ID.
- Caso contrário (qualquer outra mensagem de atendimento ou dúvida), chame APENAS a ferramenta classificar_intencao passando o texto da mensagem.

Não invente informações.
""" 

def criar_tool_classificar(token: str) -> FunctionTool:

    @function_tool
    async def classificar_intencao(dto: PredictRequestDTO) -> dict:
        """Classifica a intenção de uma mensagem de atendimento."""

        try:
            async with httpx.AsyncClient(verify=False) as client:

                response = await client.post(
                    "https://localhost:8080/predict/classify",
                    json=dto.model_dump(mode="json"),
                    timeout=5,
                    headers={
                        "Authorization": f"Bearer {token}"
                    }
                )

                response.raise_for_status()

                return response.json()

        except Exception as e:
            print("ERRO REAL NA TOOL:", repr(e))
            raise

    return classificar_intencao

def criar_tool_buscar_predicao(token: str) -> FunctionTool:

    @function_tool
    def buscar_predicao(prediction_id: int) -> dict:
        """Busca uma predição já realizada pelo seu ID na API FastAPI local."""

        print(prediction_id)
        try:
            response = requests.get(
                f"https://localhost:8080/predict/{prediction_id}",
                timeout=5,
                verify=False,
                headers={
                    "Authorization": f"Bearer {token}"
                }
            )

            response.raise_for_status()

            return response.json()

        except Exception as e:
            print("ERRO REAL NA TOOL:", repr(e))
            raise

    return buscar_predicao

def configurar_agent(tool_use_behavior: str, tool_choice: str, tools: list[Tool]):
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY não configurada")

    client = AsyncOpenAI(
        api_key=os.environ["GROQ_API_KEY"],
        base_url="https://api.groq.com/openai/v1"
    )

    model = OpenAIChatCompletionsModel(
        model="openai/gpt-oss-20b",
        openai_client=client
    )

    agent = Agent(
        name="Atendente",
        model=model,
        instructions=instructions,
        tools=tools,
        tool_use_behavior=tool_use_behavior,
        model_settings=ModelSettings(tool_choice=tool_choice),
    )
    return agent

async def _executar_agente(
    agent: Agent,
    texto: str,
    descricao_modo: str,
    retornar_texto: bool = False
) -> PredictFullResponseDTO | dict:
    resposta = await Runner.run(agent, texto)
    resultado = resposta.final_output

    tools_chamadas = [
        getattr(item.raw_item, "name", None)
        for item in resposta.new_items
        if type(item).__name__ == "ToolCallItem"
    ]

    print(f"\n=== DEMONSTRAÇÃO: {descricao_modo} ===")
    print(f"tool_use_behavior: {agent.tool_use_behavior}")
    print(f"tool_choice: {agent.model_settings.tool_choice}")
    print(f"Chamadas ao LLM (raw_responses): {len(resposta.raw_responses)}")
    print(f"Tools executadas: {tools_chamadas}")
    print(f"Resultado Final: {resultado}")
    print("=" * 50)

    if retornar_texto:
        return {"resposta": str(resultado)}

    if isinstance(resultado, PredictFullResponseDTO):
        return resultado

    if isinstance(resultado, str):
        resultado = ast.literal_eval(resultado)

    return PredictFullResponseDTO.model_validate(resultado)

async def classificar_groq_auto (dto: PredictRequestDTO, token: str) -> PredictFullResponseDTO:
    tools = [criar_tool_classificar(token), criar_tool_buscar_predicao(token)]
    agent = configurar_agent("stop_on_first_tool", "auto", tools)
    return await _executar_agente(agent, dto.text, "(tool_choice='auto' e tool_use_behavior='stop_on_first_tool')")

async def classificar_groq_demoforce (dto: PredictRequestDTO, token: str) -> PredictFullResponseDTO:
    tools = [criar_tool_classificar(token)]
    agent = configurar_agent("stop_on_first_tool", "classificar_intencao", tools)
    return await _executar_agente(agent, dto.text, "(tool_choice='classificar_intencao' e tool_use_behavior='stop_on_first_tool')")

async def classificar_groq_run_llm_again (dto: PredictRequestDTO, token: str) -> dict:
    tools = [criar_tool_classificar(token), criar_tool_buscar_predicao(token)]
    agent = configurar_agent("run_llm_again", "auto", tools)
    return await _executar_agente(agent, dto.text, "(tool_choice='auto' e tool_use_behavior='run_llm_again')", retornar_texto=True)