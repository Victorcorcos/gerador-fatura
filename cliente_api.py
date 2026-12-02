# cliente_api.py
"""
Cliente para interação com a API GraphQL.
Responsável por autenticação e consultas de dados.
"""

import sys
from datetime import datetime
from getpass import getpass

import requests
from config import API_URL, API_HEADERS, LOGIN_CREDENTIALS


class ClienteAPI:
    
    def __init__(self):
        self.token = None
        self.headers = API_HEADERS.copy()
    
    def fazer_login(self):
        login_payload = {
            "query": """mutation login($email: String!, $password: String!) {
                logIn(input: { email: $email, password: $password }) {
                    token
                    preAuthToken
                    email
                    role 
                }
            }""",
            "variables": {
                "email": LOGIN_CREDENTIALS["email"],
                "password": LOGIN_CREDENTIALS["password"]
            }
        }
        
        response = requests.post(API_URL, headers=self.headers, json=login_payload)
        response.raise_for_status()

        data = response.json()
        erros = data.get('errors')
        if erros:
            if any(
                erro.get('message', '').strip().casefold()
                == 'please wait a few minutes before requesting a new code'
                for erro in erros
            ):
                raise RuntimeError(
                    "A API limitou temporariamente os pedidos de código de login. "
                    "Aguarde alguns minutos antes de executar o gerador novamente."
                )
            raise RuntimeError(f"Erro no login: {erros}")

        login = data['data']['logIn']
        self.token = login.get('token')
        if not self.token and login.get('preAuthToken'):
            self.token = self._verificar_codigo_login(login['preAuthToken'])
        if not self.token:
            raise RuntimeError("A API retornou o login sem um token de acesso.")

        print("Login realizado com sucesso!")
        return self.token

    def _verificar_codigo_login(self, token_pre_auth):
        if not sys.stdin.isatty():
            raise RuntimeError(
                "O Digitalize solicitou um código. Execute o gerador em um terminal "
                "interativo para digitá-lo."
            )

        codigo = getpass("Digite o código de verificação do Digitalize: ").strip()
        if not codigo:
            raise RuntimeError("Nenhum código de verificação foi informado.")

        payload = {
            "query": """mutation VerifyTwoFactor(
                $email: String!, $preAuthToken: String!, $twoFactorCode: String!, $type: String!
            ) {
                verifyTwoFactor(input: {
                    email: $email, preAuthToken: $preAuthToken, twoFactorCode: $twoFactorCode,
                    type: $type
                }) {
                    token
                    authenticated
                }
            }""",
            "variables": {
                "email": LOGIN_CREDENTIALS["email"],
                "preAuthToken": token_pre_auth,
                "twoFactorCode": codigo,
                "type": "login"
            }
        }
        resposta = requests.post(API_URL, headers=self.headers, json=payload)
        resposta.raise_for_status()
        dados = resposta.json()
        verificacao = (dados.get('data') or {}).get('verifyTwoFactor') or {}
        if dados.get('errors') or not verificacao.get('authenticated') or not verificacao.get('token'):
            raise RuntimeError("A API não confirmou o código de verificação do Digitalize.")

        return verificacao['token']
    
    def buscar_dados_timesheet(self, data_inicio, data_fim):
        if not self.token:
            raise Exception("Token não encontrado. Faça login primeiro.")

        data_inicio_dt = datetime.strptime(data_inicio, "%d/%m/%Y")

        periodo = data_inicio_dt.strftime("%Y-%m")

        query_payload = {
            "query": """{
                records(where: {
                    sheet: { key_regex: "timesheet" }
                    dynamicFields: { month_regex: "%s" }
                } order: { updatedAt: DESC }) {
                    count
                    data {
                        id
                        dynamicFields
                        dynamicAssociations
                    }
                }
            }""" % periodo,
            "variables": {}
        }

        headers_auth = self.headers.copy()
        headers_auth['Authorization'] = self.token

        try:
            print("Enviando requisição com autenticação padrão...")
            response = requests.post(API_URL, headers=headers_auth, json=query_payload)

            if response.status_code == 200:
                data = response.json()

                if 'errors' not in data:
                    total = data['data']['records']['count']
                    print(f"Dados recuperados com sucesso! Total de registros: {total}")
                    return data['data']['records']['data']
                else:
                    print(f"Erro na consulta: {data['errors']}")
            else:
                print(f"Status {response.status_code} na resposta da API.")

        except requests.exceptions.HTTPError as e:
            print(f"Erro HTTP: {e}")
            raise
        except Exception as e:
            print(f"Erro geral: {e}")
            raise

        raise Exception("Erro ao buscar dados do timesheet.")
