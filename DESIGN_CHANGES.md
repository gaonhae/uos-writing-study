# DESIGN_CHANGES

## (a) 재사용한 CSS 변수 및 클래스
- **CSS 변수**: `--bg`, `--text`, `--font-sans`, `--brand`, `--brand-soft`, `--err`, `--err-soft`, `--radius-sm`, `--radius-md` (라이트/다크 모드 자동 대응)
- **기존 클래스**: `.card`, `.badge`, `.badge-brand`, `.search-input`, `.btn`, `.btn-primary`

## (b) 변경 사항
- 인라인 스타일을 제거하고 충돌 방지 접두사(`bs-`) `<style>` 블록을 주입해 기존 앱 홈 화면의 당근 스타일 카드·입력창·버튼 톤과 통일했다.
- 모바일 세로 화면(360~430px)과 데스크톱 중앙 카드(`max-width: 400px`) 모두 대응하고 다크모드 CSS 변수를 그대로 상속받게 했다.
- 오류 문구(`#bse`)를 `--err` / `--err-soft` 배지 박스로 정리하고 비어 있을 때는 숨기도록 처리했다.
- `--brand-soft` 배경과 `--brand` 좌측 강조선이 있는 별도 안내 박스(`.bs-notice`)에 기기 간 이어 풀기, 자동 생성/별명·숫자 일치 규칙, 분실 시 복구 불가 당부를 3줄로 배치했다.
- 기존 로그인·쿠키·Storage 후킹·오류 매핑·`API` 치환 로직과 입력 ID(`bsn`, `bsp`, `bse`)는 변경하지 않았다.
