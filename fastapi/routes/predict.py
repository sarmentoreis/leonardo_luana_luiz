from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
import joblib
import security as sc
import database.users as u
import database.predict as p
import database.connection as c
from sqlmodel import Session
from typing import List
from models import PredictRequestDTO,  PredictFullResponseDTO, TokenData
import consts.permissions as perm
from pathlib import Path
from agent import classificar_groq_auto, classificar_groq_demoforce, classificar_groq_run_llm_again

predict_router = APIRouter(
    tags=['Predict']
)

@predict_router.post('/', status_code  = status.HTTP_201_CREATED, response_model=PredictFullResponseDTO)
@sc.limiter.limit("20/minute")
async def post_predict(request: Request, body: PredictRequestDTO, token: TokenData = Depends(sc.validate_token), session: Session = Depends(c.get_session)) -> PredictFullResponseDTO:
    if not token.has_permission(perm.PREDICT_CREATE): 
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Can't create predict's data.") 
       
    prediction = p.create_predict(dto=body, owner_id=token.entity_id, session=session)
    return prediction

@predict_router.get('/', response_model = List[PredictFullResponseDTO])
@sc.limiter.limit("20/minute")
async def get_predictions(request: Request, token: TokenData = Depends(sc.validate_token), session: Session = Depends(c.get_session)) ->  List[PredictFullResponseDTO]:
    if not token.has_permission(perm.PREDICT_READ): 
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Can't access predict's data.") 

    predictions = p.get_all_predicts_by_owner_id(owner_id=token.entity_id, session=session)
    return predictions

@predict_router.get('/{id}', response_model = PredictFullResponseDTO)
@sc.limiter.limit("20/minute")
async def get_predict_by_id(request: Request, id: int, token: TokenData = Depends(sc.validate_token), session: Session = Depends(c.get_session)) ->  PredictFullResponseDTO:
    if not token.has_permission(perm.PREDICT_READ): 
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Can't access predict's data.") 

    prediction = p.get_predict_by_id(id=id, session=session)

    if prediction is None:
        raise HTTPException(status_code= status.HTTP_404_NOT_FOUND, detail="Prediction não existe")

    print(prediction.owner_id, token.entity_id)
    if not token.has_owner_id(prediction.owner_id):
        raise HTTPException(status_code= status.HTTP_404_NOT_FOUND, detail="Prediction não existe")

    return prediction

@predict_router.delete('/{id}', response_model = dict)
@sc.limiter.limit("20/minute")
async def delete_predict(request: Request, id: int, token: TokenData = Depends(sc.validate_token), session: Session = Depends(c.get_session)) -> dict:
    if not token.has_permission(perm.PREDICT_DELETE): 
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Can't delete predict's data.") 

    prediction = p.get_predict_by_id(id=id, session=session)

    if prediction is None:
        raise HTTPException(status_code= status.HTTP_404_NOT_FOUND, detail="Prediction não existe")

    if not token.has_owner_id(prediction.owner_id):
        raise HTTPException(status_code= status.HTTP_404_NOT_FOUND, detail="Prediction não existe")

    prediction = p.delete_predict(id=id, session=session)

    return {"message": "Predict deletado com sucesso."}

@predict_router.post('/classify', status_code  = status.HTTP_201_CREATED, response_model=PredictFullResponseDTO)
@sc.limiter.limit("20/minute")
async def post_classify(request: Request, body: PredictRequestDTO, token: TokenData = Depends(sc.validate_token), session: Session = Depends(c.get_session)) -> PredictFullResponseDTO:
    if not token.has_permission(perm.PREDICT_CREATE): 
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Can't classify data.") 

    texto = body.text.strip()
    if not texto:
            raise HTTPException(
                status_code=422,
                detail="A mensagem não pode estar vazia"
            )
            
    BASE_DIR = Path(__file__).resolve().parent.parent
    JOBLIB_DIR = BASE_DIR / "joblib"
    
    MODEL_PATH = JOBLIB_DIR / "melhor_classificador_intent.joblib"
    modelo = joblib.load(MODEL_PATH)
    VECTOR_PATH = JOBLIB_DIR / "vectorizer.joblib"
    vectorizer = joblib.load(VECTOR_PATH)

    X = vectorizer.transform([texto])
    intent = modelo.predict(X)[0]
    probability = modelo.predict_proba(X).max()

    prediction = p.create_predict(dto=body, owner_id=token.entity_id, session=session, intent=intent, probability=probability)
    return prediction

@predict_router.post('/classify_comllm', status_code  = status.HTTP_201_CREATED, response_model=PredictFullResponseDTO)
@sc.limiter.limit("20/minute")
async def post_classify(request: Request, body: PredictRequestDTO, token: TokenData = Depends(sc.validate_token), session: Session = Depends(c.get_session)) -> PredictFullResponseDTO:
    if not token.has_permission(perm.PREDICT_CREATE): 
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Can't classify data.") 

    texto = body.text.strip()
    if not texto:
            raise HTTPException(
                status_code=422,
                detail="A mensagem não pode estar vazia"
            )

    resposta = await classificar_groq_auto(dto = body, token = token.token_jwt)
    return resposta

@predict_router.post('/classify_comllm_demoforce', status_code  = status.HTTP_201_CREATED, response_model=PredictFullResponseDTO)
@sc.limiter.limit("20/minute")
async def post_classify(request: Request, body: PredictRequestDTO, token: TokenData = Depends(sc.validate_token), session: Session = Depends(c.get_session)) -> PredictFullResponseDTO:
    if not token.has_permission(perm.PREDICT_CREATE): 
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Can't classify data.") 

    texto = body.text.strip()
    if not texto:
            raise HTTPException(
                status_code=422,
                detail="A mensagem não pode estar vazia"
            )

    resposta = await classificar_groq_demoforce(dto = body, token = token.token_jwt)
    return resposta


@predict_router.post('/classify_llm_again', status_code  = status.HTTP_201_CREATED, response_model=dict)
@sc.limiter.limit("20/minute")
async def post_classify(request: Request, body: PredictRequestDTO, token: TokenData = Depends(sc.validate_token), session: Session = Depends(c.get_session)) -> dict:
    if not token.has_permission(perm.PREDICT_CREATE): 
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Can't classify data.") 

    texto = body.text.strip()
    if not texto:
            raise HTTPException(
                status_code=422,
                detail="A mensagem não pode estar vazia"
            )

    resposta = await classificar_groq_run_llm_again(dto = body, token = token.token_jwt)
    return resposta