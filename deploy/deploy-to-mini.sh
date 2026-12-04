#!/usr/bin/env bash
# Đưa mã nguồn từ máy dev lên mac mini công ty rồi khởi động lại dịch vụ.
#
# Chạy TRÊN MÁY DEV:
#     bash deploy/deploy-to-mini.sh            # thử khô, không đụng gì
#     bash deploy/deploy-to-mini.sh --yes      # làm thật
#
# Vì sao script này tồn tại thay vì gõ rsync bằng tay: ngày 16/09 một phiên
# suýt rsync vào alias `mini`, mà alias đó trỏ về CHÍNH MÁY DEV
# (nam-mini-m4.local) — tức là đè lên worktree đang gõ dở. Cổng `hostname` ở
# bước 0 biến cái suýt đó thành thứ máy chặn được.
#
# Máy đích chạy production của đội khác (Promax, ollama, glances), không sudo,
# đĩa còn hẹp. Vì thế: CHỈ `kickstart -k` đúng label của mình, KHÔNG `bootout`
# bất cứ thứ gì, và đếm label hàng xóm trước/sau.
set -euo pipefail

# Mã thoát riêng cho từng kết cục, để người gọi (và người đọc log) phân biệt
# được "sai máy" với "có người đang tải" — hai ca đòi hai việc khác nhau.
RC_SAI_MAY=1        # máy đích không phải mini
RC_CAY_BAN=2        # cây chưa commit / chưa đẩy
RC_DANG_TAI=3       # có job đang chạy hoặc đang chờ
RC_NGHIEM_THU=4     # đẩy xong nhưng nghiệm thu trượt
RC_DO_HONG=5        # không đọc được số job — phép đo hỏng, KHÁC "đang bận"
RC_MOC=6            # mã mới đã chạy + nghiệm thu qua, nhưng KHÔNG ghi được mốc .deployed-sha
RC_BANG_MAY=7       # bảng máy đích (deploy/may-dich.sh): tên máy lạ — đặt trong chính bảng
RC_GIAI_SE_MAT=8    # có job "Cần xác minh" mà cờ giải trên máy đích TẮT — khởi động lại sẽ kết thúc chúng
RC_PHU_THUOC=9      # pyproject.toml đổi nhưng cài phụ thuộc trên mini trượt — chưa kickstart

# HOST + EXPECT_HOST (tên máy đích sau khi chuẩn hoá: `hostname` thật trả về dạng
# "Autos-Mac-mini.local" — hoa đầu, có đuôi .local — nên so khớp đúng chữ sẽ chặn
# nhầm chính mình) lấy từ bảng máy đích dùng chung với rollback-on-mini.sh.
# `readlink -f` theo symlink tới tệp thật: gọi qua link đặt ngoài `deploy/` vẫn thấy bảng.
# shellcheck source=deploy/may-dich.sh
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/may-dich.sh"
REMOTE_REPO="Projects/video-download"
LABEL="com.astronex.videodl"
PORT=7870
STAMP="$(date +%y%m%d-%H%M%S)"
# Đường TƯƠNG ĐỐI có chủ ý: rsync tính --backup-dir theo thư mục ĐÍCH, còn
# "$HOME/..." sẽ nở ở máy dev (/Users/macos) chứ không phải home của nobi_auto
# bên kia — bản lui sẽ nằm sai chỗ, hoặc không ghi được.
BACKUP_DIR="../video-download-truoc-$STAMP"

# Một danh sách DUY NHẤT cho cả thử khô lẫn lần chạy thật. Hai danh sách rời
# nhau thì thử khô thành lời nói dối ngay lần đầu ai đó sửa một bên.
#
# `deploy/run-service.sh` là thứ launchd THỰC SỰ gọi
# (ProgramArguments trong com.astronex.videodl.plist), nhưng nó do
# mini-setup.sh SINH RA TRÊN MINI và không có trong git. Không loại nó ra thì
# --delete xoá đúng file đang chạy dịch vụ; KeepAlive=true nên nó chết và
# không dựng lại được. Thử khô ngày 16/09 bắt được đúng ca này.
EXCLUDES=(
  --exclude='.venv'
  --exclude='.git'
  --exclude='web/data'
  --exclude='assets/ffmpeg-static'
  --exclude='deploy/run-service.sh'
  --exclude='__pycache__'
  # Ghim TƯỜNG MINH, không trông vào `.gitignore` bên dưới — đổi tệp đó thì ba
  # dòng này vẫn giữ:
  # - `.claude/`: ghi chú nội bộ của agent. Trước 23/09 rsync đẩy nó lên máy
  #   DÙNG CHUNG (`~` là 750, nhóm staff đọc được). Không thuộc về prod.
  # - `.pytest_cache/`: rác của pytest trên máy dev.
  # - `*.egg-info/`: mini CẦN `src/tiktok_music_downloader.egg-info` cho bản cài
  #   editable trong venv. Bị loại trừ nghĩa là `--delete` KHÔNG BAO GIỜ chạm nó
  #   ở phía nhận — đó là lý do chính của dòng này, không phải để bớt tệp gửi.
  --exclude='.claude/'
  --exclude='.pytest_cache/'
  --exclude='*.egg-info/'
  # Mốc "commit đang chạy trên mini" — chỉ sống ở đích, do bước cuối ghi (xem
  # `deploy/prune-git-deleted-files.sh`). Không loại ra thì nó thành mồ côi.
  --exclude='/.deployed-sha'
  --exclude='/.deployed-sha.tmp'
  # Mọi thứ git bỏ qua cũng không thuộc về prod: cây "sạch" ở bước 1 là theo
  # `git status`, mà `git status` không nhìn tệp ignore — thiếu dòng này thì rác
  # ignore trên máy dev đi thẳng lên mini (đo 23/09: 25 tệp). Đo cùng ngày:
  # `git ls-files -ci --exclude-standard` = 0 (không tệp tracked nào khớp mẫu
  # ignore) và tập nguồn mới thiếu 0 tệp so với `git ls-files`.
  --exclude-from='.gitignore'
)

THAT=0
[ "${1:-}" = "--yes" ] && THAT=1

cd "$(git rev-parse --show-toplevel)"
# shellcheck source=deploy/verify-synced-files.sh
. deploy/verify-synced-files.sh
# shellcheck source=deploy/prune-git-deleted-files.sh
. deploy/prune-git-deleted-files.sh
# shellcheck source=deploy/install-deps-when-pyproject-changed.sh
. deploy/install-deps-when-pyproject-changed.sh
say() { printf '\n== %s\n' "$*"; }

# Đọc mốc lần deploy trước và gỡ tệp đã xoá khỏi git. Dùng CHUNG cho thử khô
# (THAT=0: chỉ liệt) và lần thật (THAT=1: gỡ + đo lại) để thử khô diễn tập đúng
# đường thật. Trả mã của `don_tep_xoa_theo_git`, hoặc 6 khi mini chưa có mốc.
don_tep_xoa() {
  local moc r=0
  moc="$(doc_moc_da_deploy "$HOST" "$REMOTE_REPO")" || r=$?
  case "$r" in
    0) echo "   mốc lần deploy trước: $moc" ;;
    6) echo "   ⚠ mini CHƯA CÓ mốc .deployed-sha — không biết tệp nào đã xoá khỏi git từ lần trước." >&2
       echo "     Lượt này KHÔNG gỡ gì (CHƯA PHÂN ĐỊNH, không phải '0 tệp'); cuối chuyến sẽ ghi mốc." >&2
       return 6 ;;
    *) echo "   ⚠ không đọc được mốc .deployed-sha trên mini — PHÉP ĐO HỎNG, không gỡ gì." >&2
       return 5 ;;
  esac
  don_tep_xoa_theo_git "$moc" "$SHA" "$HOST:~/$REMOTE_REPO/" "$HOST" "$REMOTE_REPO" \
                       "$BACKUP_DIR" "$THAT" "${EXCLUDES[@]}"
}

# Cài lại phụ thuộc khi pyproject.toml đổi từ mốc lần trước (hoặc chưa có mốc). Dùng CHUNG cho thử khô
# (chỉ in lệnh sẽ chạy) và lần thật. Trả mã của `cai_phu_thuoc_neu_pyproject_doi`.
cai_phu_thuoc() {
  local moc="" r=0
  moc="$(doc_moc_da_deploy "$HOST" "$REMOTE_REPO")" || r=$?
  cai_phu_thuoc_neu_pyproject_doi "$r" "$moc" "$SHA" "$HOST" "$REMOTE_REPO" "$THAT"
}

# --- 0. CỔNG: máy bên kia có đúng là mini công ty không? ---------------------
# Đây là cổng quan trọng nhất trong script. Không có nó, một alias trỏ sai là
# đủ để rsync đè lên máy dev.
say "0. Kiểm máy đích"
echo "   máy đích: $HOST (VIDEODL_MAY_DICH=$MAY_DICH, mong hostname: $EXPECT_HOST)"
# `|| …`: ssh chết (255) dưới `set -euo pipefail` sẽ thoát NGAY bằng 255, im
# lặng — stderr đã bị `2>&1` nuốt vào biến. Không đọc được tên máy là PHÉP ĐO
# HỎNG, không phải "sai máy".
remote_host="$(ssh -o ConnectTimeout=10 -o BatchMode=yes "$HOST" 'hostname' 2>&1 | tail -1)" || {
  echo "DỪNG: không ssh được tới $HOST để hỏi tên máy — PHÉP ĐO HỎNG (nhận: '$remote_host')." >&2
  exit "$RC_DO_HONG"
}
norm="$(printf '%s' "$remote_host" | tr '[:upper:]' '[:lower:]' | sed 's/\.local$//')"
echo "   hostname bên kia: $remote_host  (chuẩn hoá: $norm)"
if [ "$norm" != "$EXPECT_HOST" ]; then
  echo "DỪNG: máy đích không phải $EXPECT_HOST." >&2
  echo "      Nếu nó ra nam-mini-m4 thì bạn đang trỏ về chính máy dev." >&2
  exit "$RC_SAI_MAY"
fi

# --- 1. CỔNG: mã nguồn đã commit và đã đẩy chưa? -----------------------------
# Deploy một cây dirty thì cái đang chạy trên mini không còn tương ứng với bất
# kỳ commit nào — không ai lui được, và không ai nói được "prod đang chạy gì".
say "1. Kiểm cây mã nguồn"
if [ -n "$(git status --porcelain)" ]; then
  echo "DỪNG: cây còn thay đổi chưa commit. Commit hoặc dọn trước." >&2
  git status --porcelain >&2
  exit "$RC_CAY_BAN"
fi
SHA="$(git rev-parse HEAD)"
if [ -z "$(git branch -r --contains HEAD)" ]; then
  echo "DỪNG: commit $SHA chưa có trên origin. Đẩy trước đã." >&2
  exit "$RC_CAY_BAN"
fi
echo "   HEAD $SHA — sạch, đã có trên origin"

# --- 2. Đếm hàng xóm TRƯỚC ---------------------------------------------------
# So DANH SÁCH TÊN, không so SỐ ĐẾM. Đếm không phân định được ca xấu nhất:
# mất `com.astronex.videodl` mà mọc thêm một label khác thì tổng vẫn bằng nhau
# và cổng dưới báo xanh. Luật này chốt ở commit a479522 nhưng chỉ sửa plan —
# script vẫn đếm tới tận 22/09, và ba chuyến deploy hôm đó qua cổng bằng tay.
say "2. Ghi TÊN label astronex trước khi đụng"
# Lấy `launchctl list` THÔ rồi lọc ở máy dev. Bản trước lọc ở phía xa kèm
# `|| true`, nên ssh chết ra danh sách RỖNG — và rỗng trước = rỗng sau thì cổng
# dưới in "không đổi": xanh giả đúng lúc không đo được gì. Tách hai việc: ssh
# trượt ⇒ hàm trả khác 0; không có label astronex nào ⇒ danh sách rỗng hợp lệ.
ten_label() {
  local tho
  tho="$(ssh "$HOST" "launchctl list")" || return 1
  printf '%s\n' "$tho" | awk 'NR>1 {print $3}' | grep -i astronex | sort || true
}
# Control cho chính phép đo: danh sách thật CHẮC CHẮN có label của mình (bước 4
# sắp kickstart nó). Không thấy nó ⇒ hoặc đo sai máy/sai user, hoặc dịch vụ chưa
# cài — cả hai đều không phải lúc để deploy.
truoc="$(ten_label)" || {
  echo "DỪNG: không đọc được launchctl trên $HOST — PHÉP ĐO HỎNG." >&2
  exit "$RC_DO_HONG"
}
echo "$truoc" | sed 's/^/   /'
if ! printf '%s\n' "$truoc" | grep -qx "$LABEL"; then
  echo "DỪNG: danh sách label không có $LABEL — phép đo không thấy chính dịch vụ này." >&2
  exit "$RC_DO_HONG"
fi


# --- 2b. CỔNG: có ai đang tải không? -----------------------------------------
# `kickstart -k` ở bước 4 giết tiến trình rồi dựng lại, nên một job đang chạy
# chết giữa chừng.
#
# Cổng này KHÔNG phải để giữ DB đúng — repo đã lo: `JobWorker.start()` quét
# `running` thành `interrupted` ở lượt khởi động kế tiếp (`web/queue.py`), và
# `quet_jar_tam` dọn jar cookie tạm (`web/app.py`). Thứ nó bảo vệ là CÔNG CỦA
# NGƯỜI DÙNG: job 10 ngày 22/09 chạy 44 phút và đã đọc 10 trang index. Cắt
# ngang thì người tạo mất cả thời gian LẪN khẩu phần — `so_trang` ghi tăng dần
# ngay khi tiêu, nên trần 800 trang/ngày đã trừ rồi; chạy lại là trừ lần nữa.
#
# Đứng TRƯỚC rsync, không phải giữa rsync và kickstart: chặn ở đây thì máy đích
# không bị đụng một byte nào. Chặn sau rsync sẽ để lại trạng thái lệch — tệp MỚI
# nằm trên đĩa trong khi tiến trình CŨ đang phục vụ, và `KeepAlive=true` nghĩa là
# một lần crash bất kỳ sau đó sẽ dựng lên bản mới vào lúc không ai định.
#
# ⚠ Còn một khe không bịt: job được tạo TRONG lúc rsync chạy (vài giây) vẫn bị
# bước 4 cắt. Chấp nhận — job đó mới chạy vài giây, mất gần như không gì, còn
# đóng khe thì phải kiểm hai lần và vẫn không kín.
#
# Và đứng TRƯỚC lối thoát của thử khô: nếu nó nằm sau, `--dry-run` sẽ báo
# xanh cho một lần chạy thật mà đáng lẽ bị chặn — thử khô khi đó không còn
# diễn tập cùng đường với lần chạy thật, tức là một lời hứa nó không giữ được.
# (Đo 23/09: bản đầu đặt sau, thử khô nhảy thẳng từ bước 2 sang "THỬ KHÔ".)
#
# Câu SELECT lấy từ `plans/260917-1445-plan-tong-de-dong-tool/plan.md`, mục
# "30 giây trước Deploy".
#
# KHÔNG dùng `sqlite3 -readonly`: DB này chạy WAL, mở read-only trượt với
# "unable to open database file (14)" vì nó cần ghi được `-shm`.
# ⚠ `sqlite3 -readonly <db> 'SELECT 1'` thì LẠI CHẠY — `SELECT 1` không chạm
# bảng nên không cần WAL. Dùng nó làm đối chứng là tự cấp chứng nhận.
say "2b. Kiểm có job đang chạy không"
# `|| dang_tai=""`: lệnh xa trượt (ssh 255, sqlite 1) dưới `set -e` sẽ thoát
# ngay bằng mã của NÓ — mã 1 trùng "sai máy" — và không bao giờ tới `case` dưới.
# Ép về chuỗi rỗng để `case` nói đúng: phép đo hỏng.
#
# Không chặn `cancelled` (đã kết thúc) và `cho_xac_minh` ("Cần xác minh": chờ NGƯỜI bấm giải, có thể tới 24 giờ — chặn nó
# là chặn mọi lần deploy trong lúc đó). Không có tiến trình nào đang chạy cho `cho_xac_minh`, và lượt khởi động kế tiếp
# với cờ BẬT để nguyên nó, kể cả mốc 24 giờ (`mark_running_as_interrupted`, web/models.py). Vẫn CHẶN `cho_giai`/`dang_*`
# (người đang giải: khởi động lại đưa lượt về `cho_xac_minh`, mất lượt đang giải) cùng `pending`/`running`. Viết dạng
# LOẠI TRỪ: trạng thái mới về sau mặc định bị chặn cho tới khi có người xét.
dang_tai="$(ssh "$HOST" "sqlite3 ~/$REMOTE_REPO/web/data/jobs.db \"SELECT COUNT(*) FROM jobs WHERE trang_thai NOT IN ('done','failed','interrupted','cancelled','cho_xac_minh')\"")" || dang_tai=""

# Truy vấn trượt trả chuỗi RỖNG, và `[ "" != "0" ]` cũng đúng ⇒ cổng vẫn chặn.
# Chặn là hướng an toàn, nhưng thông điệp khi đó nói "N job đang chạy" trong khi
# sự thật là PHÉP ĐO HỎNG — một kết luận dụng cụ không có bằng chứng để nói.
# Tách hẳn hai ca ra, đúng vế 1 của `guard-marker-and-claim-write-ordering`.
case "$dang_tai" in
  ''|*[!0-9]*)
    echo "DỪNG: không đọc được số job đang chạy (nhận: '$dang_tai')." >&2
    echo "      Đây là PHÉP ĐO HỎNG, không phải 'đang có người tải'." >&2
    echo "      Kiểm ssh và đường dẫn jobs.db trên máy đích rồi chạy lại." >&2
    exit "$RC_DO_HONG" ;;
esac
echo "   job đang chạy/chờ: $dang_tai"
if [ "$dang_tai" != "0" ]; then
  echo "DỪNG: $dang_tai job đang chạy hoặc đang chờ — khởi động lại sẽ cắt ngang." >&2
  echo "      Chưa đụng gì tới máy đích. Đợi job xong rồi chạy lại script này." >&2
  exit "$RC_DANG_TAI"
fi

# Thay logo chạy ở bảng RIÊNG (web/data/thay_logo_log.db, tl_job_video), không có dòng trong jobs.db ⇒ cổng trên mù với nó.
# Khởi động lại giữa lúc con pha nặng đang chạy là giết con: video bị quét khởi động chạy lại từ đầu, tốn 1 lần thử (prod
# 04/12 12:12:52 — id 69 chết vì kickstart tay). Chặn: `dang_chay` (con pha nặng sống) + lượt làm lại đang dở
# (`lam_lai_dang_luc` có, chưa xong). KHÔNG chặn `cho`/`cho_agy`/`cho_nguoi` (không có con nào chạy; qua khởi động lại nguyên vẹn).
# Chưa có tệp db (máy chưa từng chạy thay logo) ⇒ 0. Truy vấn trượt ⇒ PHÉP ĐO HỎNG như cổng trên.
tl_dang="$(ssh "$HOST" "f=~/$REMOTE_REPO/web/data/thay_logo_log.db; if [ ! -e \"\$f\" ]; then echo 0; else sqlite3 \"\$f\" \"SELECT COUNT(*) FROM tl_job_video WHERE trang_thai = 'dang_chay' OR (lam_lai_dang_luc IS NOT NULL AND lam_lai_xong_luc IS NULL)\"; fi")" || tl_dang=""
case "$tl_dang" in
  ''|*[!0-9]*)
    echo "DỪNG: không đọc được số video thay logo đang xử lý (nhận: '$tl_dang') — PHÉP ĐO HỎNG." >&2
    exit "$RC_DO_HONG" ;;
esac
echo "   video thay logo đang xử lý: $tl_dang"
if [ "$tl_dang" != "0" ]; then
  echo "DỪNG: $tl_dang video thay logo đang xử lý — khởi động lại sẽ giết tiến trình và bắt chạy lại từ đầu." >&2
  echo "      Chưa đụng gì tới máy đích. Đợi xử lý xong rồi chạy lại script này." >&2
  exit "$RC_DANG_TAI"
fi

# Job "Cần xác minh" sống qua lần khởi động lại CHỈ khi cờ giải BẬT: cờ TẮT thì lượt khởi động kết thúc chúng thành
# `interrupted` (tinh_nang_giai_tat). Cờ đọc từ ~/.config/videodl/env (run-service.sh nạp file đó) — chỉ ĐẾM dòng bật,
# không in nội dung (file có secret).
cho_xm="$(ssh "$HOST" "sqlite3 ~/$REMOTE_REPO/web/data/jobs.db \"SELECT COUNT(*) FROM jobs WHERE trang_thai = 'cho_xac_minh'\"")" || cho_xm=""
case "$cho_xm" in
  ''|*[!0-9]*)
    echo "DỪNG: không đọc được số job Cần xác minh (nhận: '$cho_xm') — PHÉP ĐO HỎNG." >&2
    exit "$RC_DO_HONG" ;;
esac
echo "   job Cần xác minh: $cho_xm"
if [ "$cho_xm" != "0" ]; then
  co_bat="$(ssh "$HOST" "grep -cE '^VIDEODL_PROFILE_CAPTCHA=(1|true|yes|on)\$' ~/.config/videodl/env || true")" || co_bat=""
  case "$co_bat" in
    ''|*[!0-9]*)
      echo "DỪNG: không đọc được cờ giải trên máy đích (nhận: '$co_bat') — PHÉP ĐO HỎNG." >&2
      exit "$RC_DO_HONG" ;;
  esac
  if [ "$co_bat" = "0" ]; then
    echo "DỪNG: $cho_xm job Cần xác minh nhưng cờ VIDEODL_PROFILE_CAPTCHA trên máy đích không bật —" >&2
    echo "      khởi động lại sẽ chuyển chúng thành 'interrupted'. Bật cờ, hoặc đợi chúng xong/hết hạn." >&2
    exit "$RC_GIAI_SE_MAT"
  fi
  echo "   cờ giải BẬT ⇒ $cho_xm job Cần xác minh giữ nguyên sau khởi động lại"
fi

if [ "$THAT" -eq 0 ]; then
  say "THỬ KHÔ — dừng ở đây. Chạy lại với --yes để làm thật."
  echo "   sẽ rsync vào : $HOST:~/$REMOTE_REPO/"
  echo "   bản lui giữ ở: $HOST:~/Projects/${BACKUP_DIR#../}/"
  # CÙNG cờ với lần thật ở bước 3, kể cả `--backup --backup-dir`: openrsync
  # (máy dev lẫn mini, protocol 29) BỎ QUA `--delete` khi có `--backup-dir` —
  # đo 23/09 trên mini. Thử khô thiếu hai cờ đó từng in `*deleting` cho đúng
  # những tệp mà lần thật để nguyên, tức là diễn tập một đường không có thật.
  rsync -a --dry-run --itemize-changes --delete --backup --backup-dir="$BACKUP_DIR" \
        "${EXCLUDES[@]}" ./ "$HOST:~/$REMOTE_REPO/"
  echo "   ⚠ rsync kèm --backup-dir KHÔNG xoá tệp ở đích — bước 3b lần thật gỡ tệp đã xoá khỏi git:"
  don_tep_xoa || true
  echo "   bước 3c lần thật — phụ thuộc Python:"
  cai_phu_thuoc || true
  exit 0
fi

# --- 3. Đẩy mã, giữ bản cũ để lui -------------------------------------------
# --backup-dir giữ ĐÚNG những file bị thay/xoá, không phải cả cây: đĩa bên đó
# chỉ còn ~11GB và 194GB là của account khác.
# ⚠ `--delete` KHÔNG có tác dụng ở đây: openrsync (protocol 29, cả máy dev lẫn
# mini) bỏ qua nó khi có `--backup-dir` — đo 23/09: rsync thật lên thư mục scratch
# trên mini, tệp thừa CÒN, rc=0, itemize không có `*deleting`. Bỏ `--backup-dir`
# thì xoá được, nhưng `rollback-on-mini.sh` sống bằng chính thư mục đó. Hệ quả
# đã đo cùng ngày: không tệp code nào mồ côi trên mini (mọi tệp lệch là tệp
# git-ignore), nhưng tệp nào xoá khỏi git sẽ NẰM LẠI ⇒ bước 3b gỡ chúng.
# assets/ffmpeg-static loại ra: file lớn, mini-setup.sh cấp riêng bằng scp.
say "3. rsync (giữ bản lui ở ~/Projects/${BACKUP_DIR#../})"
# `--itemize-changes` vào TỆP, không qua pipe: pipe trả mã của lệnh cuối, và
# `set -e` sẽ không thấy rsync trượt. Danh sách này là thứ bước 5 nghiệm thu.
RSYNC_LOG="$(mktemp -t videodl-rsync)"
trap 'rm -f "$RSYNC_LOG"' EXIT
rsync_rc=0
rsync -a --delete --backup --backup-dir="$BACKUP_DIR" --itemize-changes "${EXCLUDES[@]}" \
      ./ "$HOST:~/$REMOTE_REPO/" > "$RSYNC_LOG" || rsync_rc=$?
if [ "$rsync_rc" -ne 0 ]; then
  # Trượt GIỮA CHỪNG: cây trên mini nửa mới nửa cũ trong lúc tiến trình cũ còn
  # phục vụ, và KeepAlive sẽ nạp bản lẫn lộn đó ở lần crash kế tiếp. Đây là lúc
  # DUY NHẤT cần biết tệp nào đã lên ⇒ giữ log, không để trap xoá.
  trap - EXIT
  echo "DỪNG: rsync trượt (rc=$rsync_rc) — cây trên mini có thể nửa mới nửa cũ." >&2
  echo "      Tệp đã gửi: $RSYNC_LOG" >&2
  echo "      Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
  exit "$RC_NGHIEM_THU"
fi
echo "   xong"

# --- 3b. Gỡ tệp đã xoá khỏi git ---------------------------------------------
# Trước kickstart: tiến trình mới không được thấy tệp đã xoá khỏi git (một
# module .py cũ còn nằm đó vẫn import được). Gỡ trượt ⇒ DỪNG trước kickstart —
# tiến trình cũ vẫn phục vụ, mã mới đã trên đĩa, đường lui như bước 3 trượt.
say "3b. Gỡ tệp đã xoá khỏi git kể từ lần deploy trước"
don_rc=0
don_tep_xoa || don_rc=$?
case "$don_rc" in
  0|6) ;;  # 6 = chưa có mốc: đã cảnh báo, chuyến này ghi mốc ở cuối
  *) echo "DỪNG: bước gỡ tệp xoá trả $don_rc — chưa kickstart, tiến trình cũ vẫn chạy." >&2
     echo "      Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
     [ "$don_rc" -eq 5 ] && exit "$RC_DO_HONG"
     exit "$RC_NGHIEM_THU" ;;
esac
# Cảnh báo, không chặn: mồ côi còn lại là thứ git CHƯA TỪNG biết (hoặc xoá
# trước khi có mốc) — không phải việc của máy. Lượt này nói đích còn gì thừa.
liet_mo_coi "$HOST:~/$REMOTE_REPO/" "${EXCLUDES[@]}" || true

# --- 3c. Cài phụ thuộc khi pyproject.toml đổi --------------------------------
# rsync chỉ đẩy mã; gói mới trong pyproject (vd patchright, 18/11) không tự vào venv prod. Cài TRƯỚC
# kickstart để tiến trình mới dậy trên venv đủ gói. Trượt ⇒ DỪNG, tiến trình cũ vẫn phục vụ.
say "3c. Phụ thuộc Python (pyproject.toml)"
pt_rc=0
cai_phu_thuoc || pt_rc=$?
case "$pt_rc" in
  0) ;;
  5) echo "DỪNG: không đọc được mốc để so pyproject.toml — PHÉP ĐO HỎNG, chưa kickstart." >&2
     echo "      Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
     exit "$RC_DO_HONG" ;;
  *) echo "DỪNG: cài phụ thuộc trên mini trượt (rc=$pt_rc) — chưa kickstart, tiến trình cũ vẫn chạy." >&2
     echo "      Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
     exit "$RC_PHU_THUOC" ;;
esac

# --- 4. Khởi động lại ĐÚNG label của mình ------------------------------------
say "4. kickstart -k $LABEL"
ssh "$HOST" "launchctl kickstart -k gui/\$(id -u)/$LABEL" || {
  echo "DỪNG: kickstart trượt — mã mới đã nằm trên đĩa, tiến trình có thể vẫn là bản cũ." >&2
  echo "      Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
  exit "$RC_NGHIEM_THU"
}

# --- 5. Nghiệm thu ----------------------------------------------------------
# Không hỏi "lệnh có chạy không" mà hỏi "thứ vừa đẩy có nằm trên đĩa và đang
# phục vụ không": so sha256 mọi tệp rsync gửi, rồi ba tệp tĩnh qua HTTP.
say "5. Nghiệm thu"
sleep 4
for i in 1 2 3 4 5 6 7 8 9 10; do
  # `|| true` ở PHÍA XA chỉ đỡ curl; ssh chết (255) vẫn làm `set -e` thoát bằng
  # 255, không in đường lui. Ép về rỗng để vòng thử lại và thông báo dưới chạy.
  code="$(ssh "$HOST" "curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:$PORT/healthz || true")" || code=""
  [ "$code" = "200" ] && break
  sleep 2
done
echo "   healthz: HTTP ${code:-(không đọc được)}"
if [ -z "$code" ]; then
  echo "DỪNG: 10 lượt không ssh được để hỏi healthz — PHÉP ĐO HỎNG, không phải 'không lên'." >&2
  echo "      Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
  exit "$RC_DO_HONG"
fi
# 503 = web lên nhưng LỖI CẤU HÌNH (vd VIDEODL_PATCHRIGHT bật mà thiếu gói patchright/Chrome, web/app.py:healthz).
# In thân phản hồi (chỉ mã, không bí mật) để người deploy thấy lý do thay vì "không lên".
if [ "$code" = "503" ]; then
  ssh "$HOST" "curl -s --max-time 5 http://127.0.0.1:$PORT/healthz" >&2 || true
  echo "" >&2
  echo "   503 = lỗi cấu hình trình duyệt: grep '\[trinh-duyet\]' ~/Library/Logs/videodl.log trên máy đích" >&2
fi
[ "$code" = "200" ] || { echo "DỪNG: healthz không lên. Lui bằng deploy/rollback-on-mini.sh $BACKUP_DIR" >&2; exit "$RC_NGHIEM_THU"; }

# MỌI tệp rsync vừa gửi, không phải một danh sách tên cứng: deploy 23/09 chỉ
# đổi settings.js, và vòng ba-tên-cứng bên dưới vẫn in "khớp" ba lần cho một
# tệp nó không hề nhìn. Đây là so trên ĐĨA; vòng dưới so thứ đang PHỤC VỤ.
# ⚠ Với tệp .py, "khớp trên đĩa" không chứng minh tiến trình đã nạp mã mới —
# thứ đó chỉ healthz sau kickstart nói được, và nó nói rất ít.
kiem_rc=0
kiem_tep_da_dong_bo "$RSYNC_LOG" "$HOST" "$REMOTE_REPO" || kiem_rc=$?
if [ "$kiem_rc" -ne 0 ]; then
  echo "   Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
  exit "$kiem_rc"
fi

# Trang HTML được máy chủ VIẾT LẠI khi phục vụ: mọi css/js nội bộ mang `?v=<10 hex sha256>`
# (web/gan_phien_ban_tai_nguyen.py). So byte thô với tệp dev thì LỆCH theo thiết kế — deploy
# 09/10 19:54 dừng ở đây với rc=4 và không ghi mốc. Nên với trang: (1) BẮT BUỘC có `?v=` —
# thiếu nghĩa là tiến trình CŨ (trước bản viết lại) còn phục vụ; (2) bỏ `?v=` rồi mới so.
# Tải nội dung về TỆP (không qua `$(...)`: thay thế lệnh cắt dòng trống cuối ⇒ sha sai).
noi_dung="$(mktemp)"
trap 'rm -f "$RSYNC_LOG" "$noi_dung"' EXIT  # GỘP với trap của bước 3 — đặt riêng thì đè mất việc xoá log rsync
for f in index.html thay-logo.html app.js app.css; do
  local_sha="$(shasum -a 256 "web/static/$f" | cut -d' ' -f1)"
  ssh "$HOST" "curl -s --max-time 10 http://127.0.0.1:$PORT/$f" > "$noi_dung" || {
    echo "DỪNG: không đọc được $f đang phục vụ — PHÉP ĐO HỎNG." >&2
    echo "   Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
    exit "$RC_DO_HONG"
  }
  case "$f" in
    *.html)
      if ! grep -Eq '\?v=[0-9a-f]{10}"' "$noi_dung"; then
        echo "   $f: đang phục vụ KHÔNG có ?v= — tiến trình cũ còn chạy, hoặc viết lại trang hỏng" >&2
        echo "   Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
        exit "$RC_NGHIEM_THU"
      fi
      remote_sha="$(sed -E 's/\?v=[0-9a-f]{10}"/"/g' "$noi_dung" | shasum -a 256 | cut -d' ' -f1)" ;;
    *) remote_sha="$(shasum -a 256 < "$noi_dung" | cut -d' ' -f1)" ;;
  esac
  if [ "$local_sha" = "$remote_sha" ]; then
    echo "   $f: khớp"
  else
    echo "   $f: LỆCH (dev=$local_sha mini=$remote_sha)" >&2
    echo "   Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
    exit "$RC_NGHIEM_THU"
  fi
done

# Hai dòng dưới là THÔNG TIN, không phải cổng — nhưng ssh chết ở đây từng làm
# `set -e` thoát 255 im lặng NGAY SAU kickstart, không in đường lui. Đo hỏng thì
# nói là đo hỏng, và đi tiếp tới cổng label.
if cc="$(ssh "$HOST" "curl -s -D - -o /dev/null --max-time 10 http://127.0.0.1:$PORT/app.js | grep -i '^cache-control' || true")"; then
  echo "   app.js ${cc:-KHÔNG CÓ cache-control — bản cũ còn đang chạy?}"
else
  echo "   app.js cache-control: không đọc được (ssh trượt) — CHƯA KẾT LUẬN" >&2
fi

if bind="$(ssh "$HOST" "lsof -nP -iTCP:$PORT -sTCP:LISTEN 2>/dev/null | grep -c '127.0.0.1' || true")"; then
  echo "   bind 127.0.0.1: $bind (phải ≥1 — không được nghe 0.0.0.0)"
else
  echo "   bind 127.0.0.1: không đọc được (ssh trượt) — CHƯA KẾT LUẬN" >&2
fi

sau="$(ten_label)" || {
  echo "DỪNG: không đọc được launchctl sau deploy — PHÉP ĐO HỎNG, không phải 'không đổi'." >&2
  echo "   Lui bằng: bash deploy/rollback-on-mini.sh $BACKUP_DIR" >&2
  exit "$RC_DO_HONG"
}
if [ "$sau" = "$truoc" ]; then
  echo "   label astronex: danh sách TÊN không đổi"
else
  echo "   label astronex ĐỔI — kiểm ngay:" >&2
  diff <(printf '%s\n' "$truoc") <(printf '%s\n' "$sau") >&2 || true
  exit "$RC_NGHIEM_THU"
fi

px="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 https://promax.nobidigital.asia || true)"
echo "   promax hàng xóm: HTTP $px (chết là do mình, phải kiểm)"

# Mốc ghi SAU mọi cổng nghiệm thu: nó khẳng định "mini đang chạy $SHA", và lần
# deploy sau tính tệp cần gỡ từ nó. Ghi sớm hơn thì một chuyến trượt giữa chừng
# vẫn để lại mốc nói điều chưa đo.
if ! ghi_moc_da_deploy "$HOST" "$REMOTE_REPO" "$SHA"; then
  echo "DỪNG: mã mới đã chạy và nghiệm thu qua, nhưng KHÔNG ghi/đọc lại được .deployed-sha." >&2
  echo "      Lần deploy sau sẽ dùng mốc cũ (hoặc không có mốc) — tệp xoá tính rộng hơn, không sai." >&2
  exit "$RC_MOC"
fi

say "XONG — $SHA đang chạy trên $EXPECT_HOST"
echo "   Lui: bash deploy/rollback-on-mini.sh $BACKUP_DIR"
