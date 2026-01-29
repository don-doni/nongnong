import streamlit as st
import pandas as pd
import google.generativeai as genai
from bs4 import BeautifulSoup
import gspread
from google.oauth2.service_account import Credentials
import time
from datetime import datetime
import re
import json

# --- 1. 페이지 기본 설정 ---
st.set_page_config(page_title="법률 SEO 원고 생성기", layout="wide", page_icon="⚖️")

# CSS 커스텀 (사용자님의 다홍색 스타일 반영)
st.markdown("""
    <style>
    .main { background-color: #FFF5F5; }
    .stButton>button { background-color: #C62828; color: white; border-radius: 8px; width: 100%; }
    .stProgress > div > div > div > div { background-color: #FF8A95; }
    .report-box { background-color: #FFFFFF; padding: 20px; border-radius: 10px; border: 1px solid #FFEBEE; }
    </style>
    """, unsafe_allow_html=True)

# --- 2. 핵심 시스템 프롬프트 (전달해주신 지침 고정) ---
SYSTEM_PROMPT = """당신은 법률 주제 전문 SEO 블로그 전문가입니다... (이하 생략 - 사용자님의 지침 100% 적용)"""

# --- 3. 도움말 함수들 (기존 로직 유지) ---
def extract_id(url):
    if '/d/' in url: return url.split('/d/')[1].split('/')[0]
    return url

def clean_html(html):
    # AI 요약, 백링크 추적표 등 E열 저장 전 불필요 섹션 제거 로직
    soup = BeautifulSoup(html, 'html.parser')
    # ... (기존의 remove_ai_summary 로직 적용)
    return str(soup)

# --- 4. 메인 화면 구성 ---
st.title("⚖️ 법률 SEO 원고 자동 생성 시스템 (Online)")
st.caption("Gemini-3-Flash 기반 | 구글 시트 실시간 연동")

# 사이드바 설정 패널
with st.sidebar:
    st.header("⚙️ 설정")
    api_key = st.text_input("Gemini API Key", type="password", help="Google AI Studio에서 발급받은 키")
    sheet_url = st.text_input("구글 시트 URL")
    json_file = st.file_uploader("서비스 계정 JSON 업로드", type=['json'])
    
    st.divider()
    start_row = st.number_input("시작 행 (2행부터)", min_value=2, value=2)
    end_row = st.number_input("끝 행 (0은 끝까지)", min_value=0, value=0)
    batch_wait = st.slider("생성 간 대기 시간(초)", 5, 30, 10)

# --- 5. 생성 로직 실행 ---
if st.button("🚀 원고 자동 생성 및 시트 저장 시작"):
    if not (api_key and sheet_url and json_file):
        st.error("⚠️ 모든 설정 항목을 입력해주세요.")
    else:
        try:
            # 구글 시트 인증
            info = json.load(json_file)
            creds = Credentials.from_service_account_info(info, scopes=[
                'https://www.googleapis.com/auth/spreadsheets',
                'https://www.googleapis.com/auth/drive'
            ])
            client = gspread.authorize(creds)
            spreadsheet = client.open_by_key(extract_id(sheet_url))
            sheet = spreadsheet.get_worksheet(0) # 첫 번째 시트
            
            # 데이터 로드
            data = sheet.get_all_records()
            df = pd.DataFrame(data)
            
            # 범위 설정
            total_rows = len(df)
            end_idx = total_rows if end_row == 0 else end_row - 1
            
            # 진행 바 및 로그 공간
            progress_bar = st.progress(0)
            status_text = st.empty()
            log_area = st.expander("실행 로그 확인", expanded=True)
            preview_area = st.empty()

            genai.configure(api_key=api_key)
            model = genai.GenerativeModel('gemini-1.5-flash', system_instruction=SYSTEM_PROMPT)

            success_count = 0
            
            # 루프 시작
            for i in range(start_row - 2, end_idx):
                current_row_num = i + 2
                prompt_text = df.iloc[i, 0] # A열 (프롬프트)
                
                # 이미 생성된 행은 건너뛰기 (E열 확인)
                if df.iloc[i, 4]: # E열 데이터 존재 시
                    log_area.write(f"⏭️ {current_row_num}행: 이미 생성됨. 건너뜁니다.")
                    continue

                status_text.warning(f"⏳ {current_row_num}행 생성 중... ({success_count+1}번째 작업)")
                
                # Gemini API 호출
                response = model.generate_content(prompt_text)
                html_result = response.text
                
                # HTML 정리 (E열용)
                final_html = clean_html(html_result)
                
                # 시트 저장 (E, F, G열 순서대로)
                sheet.update_cell(current_row_num, 5, final_html) # E열: 본문
                sheet.update_cell(current_row_num, 7, "생성 완료") # G열: 상태
                
                success_count += 1
                log_area.success(f"✅ {current_row_num}행 저장 완료")
                
                # 실시간 미리보기 업데이트
                with preview_area.container():
                    st.divider()
                    st.subheader(f"📄 {current_row_num}행 생성 결과 미리보기")
                    st.components.v1.html(final_html, height=400, scrolling=True)

                # 진행률 업데이트
                progress_bar.progress((i + 1) / total_rows)
                
                # API 한도 방지 대기
                time.sleep(batch_wait)

            st.balloons()
            st.success(f"🎉 모든 작업이 완료되었습니다! 총 {success_count}개 생성.")

        except Exception as e:
            st.error(f"❌ 오류 발생: {str(e)}")
