import os
import random
import shutil
import subprocess
from datetime import datetime, timedelta, time as dt_time
from tkinter import Tk, Label, Entry, Button, filedialog, Checkbutton, BooleanVar
from tkcalendar import DateEntry
from PIL import Image
import piexif

# ---------------- Utilitários de GUI ----------------
def escolher_pasta(entry_widget):
    pasta = filedialog.askdirectory()
    if pasta:
        entry_widget.delete(0, "end")
        entry_widget.insert(0, pasta)

# ---------------- Parâmetros de hora ----------------
def parse_hour_field(hora_str):
    hora_str = (hora_str or "").strip()
    if hora_str == "":
        return (None, None, None)
    parts = hora_str.split(":")
    try:
        if len(parts) == 1:
            return (int(parts[0]), None, None)
        elif len(parts) == 2:
            return (int(parts[0]), int(parts[1]), None)
        elif len(parts) == 3:
            return (int(parts[0]), int(parts[1]), int(parts[2]))
    except:
        return (None, None, None)
    return (None, None, None)

def build_time(hour_pat, minute_pat, second_pat, hour_range=None):
    if hour_range is not None:
        h1, h2 = hour_range
        if h1 > h2: h1, h2 = h2, h1
        hour = random.randint(h1, h2)
        minute = random.randint(0,59)
        second = random.randint(0,59)
        return dt_time(hour, minute, second)
    hour = hour_pat if hour_pat is not None else random.randint(0,23)
    minute = minute_pat if minute_pat is not None else random.randint(0,59)
    second = second_pat if second_pat is not None else random.randint(0,59)
    return dt_time(hour, minute, second)

# ---------------- Tipo de arquivo ----------------
IMAGE_JPEG_EXTS = {".jpg", ".jpeg"}
IMAGE_OTHER_EXTS = {".png"}  # PNG não tem EXIF padrão, vamos tratar via ffmpeg
GIF_EXTS = {".gif"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".3gp"}

def is_tool_available(cmd_name="ffmpeg"):
    try:
        subprocess.run([cmd_name, "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        return True
    except Exception:
        return False

FFMPEG_OK = is_tool_available("ffmpeg")

def ensure_unique_path(base_path):
    """
    Se o arquivo já existir, acrescenta _1, _2, ... antes da extensão.
    """
    if not os.path.exists(base_path):
        return base_path
    root, ext = os.path.splitext(base_path)
    idx = 1
    while True:
        candidate = f"{root}_{idx}{ext}"
        if not os.path.exists(candidate):
            return candidate
        idx += 1

# ---------------- Processadores ----------------
def process_image_jpeg(src_path, dst_path, horario_foto, marca, modelo, software, gps_on, lat, lon):
    """Processa JPG/JPEG inserindo EXIF novo (limpa anteriores)."""
    img = Image.open(src_path).convert("RGB")
    width, height = img.size

    agora_exif = horario_foto.strftime("%Y:%m:%d %H:%M:%S")

    zeroth_ifd = {
        piexif.ImageIFD.Make: marca,
        piexif.ImageIFD.Model: modelo,
        piexif.ImageIFD.Software: software,
        piexif.ImageIFD.Orientation: 1,
    }
    exif_ifd = {
        piexif.ExifIFD.DateTimeOriginal: agora_exif,
        piexif.ExifIFD.DateTimeDigitized: agora_exif,
        piexif.ExifIFD.LensMake: marca,
        piexif.ExifIFD.LensModel: modelo + " rear camera",
        piexif.ExifIFD.PixelXDimension: width,
        piexif.ExifIFD.PixelYDimension: height,
    }
    gps_ifd = {}
    if gps_on:
        gps_ifd = {
            piexif.GPSIFD.GPSLatitudeRef: "N" if lat >= 0 else "S",
            piexif.GPSIFD.GPSLongitudeRef: "E" if lon >= 0 else "W",
        }

    exif_dict = {"0th": zeroth_ifd, "Exif": exif_ifd, "GPS": gps_ifd}
    exif_bytes = piexif.dump(exif_dict)
    dst_path = ensure_unique_path(dst_path)
    img.save(dst_path, "JPEG", exif=exif_bytes, quality=95, subsampling=0)
    return dst_path

def process_with_ffmpeg(src_path, dst_path, horario_foto):
    """
    Para PNG, GIF e VÍDEOS:
    - Remove metadados (map_metadata -1)
    - Escreve creation_time no container quando aplicável
    - Faz stream copy (-c copy) para não re-encodar quando possível
    """
    if not FFMPEG_OK:
        raise RuntimeError("ffmpeg não encontrado no PATH. Instale o ffmpeg para processar vídeos/GIF/PNG.")

    # creation_time em formato ISO 8601 com Z (UTC). Aqui usamos tempo 'naive'; ajuste se quiser timezone.
    creation_iso = horario_foto.strftime("%Y-%m-%dT%H:%M:%S")

    # Para GIF, alguns containers não respeitam creation_time; ainda assim removemos metadados.
    # Para PNG, usamos container mp4? Não. Vamos apenas remover metadados via ffmpeg mantendo formato de entrada.
    # -map_metadata -1 remove todos os metadados do container.
    # -c copy para evitar re-encode quando suportado pelo formato/codec.
    # Para alguns formatos (ex: GIF), -c copy funciona; se falhar, tentaremos fallback sem -c copy.

    ext = os.path.splitext(dst_path)[1].lower()
    cmd = [
        "ffmpeg", "-y",
        "-i", src_path,
        "-map_metadata", "-1",
        "-metadata", f"creation_time={creation_iso}Z",
        "-c", "copy",
        dst_path
    ]

    # Executa tentativa com -c copy
    run = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if run.returncode != 0:
        # Fallback: re-encode mínimo (pode ser necessário em alguns casos como GIF com códec incompatível com copy)
        # Escolhas simples de codec para manter compatibilidade:
        if ext in (".gif",):
            cmd_fallback = [
                "ffmpeg", "-y",
                "-i", src_path,
                "-map_metadata", "-1",
                "-metadata", f"creation_time={creation_iso}Z",
                "-filter_complex", "[0:v]split[v0][v1];[v0]palettegen[p];[v1][p]paletteuse",
                dst_path
            ]
        elif ext in (".png",):
            # PNG imagem estática (se o ffmpeg não copiar, re-encoda como PNG novamente)
            cmd_fallback = [
                "ffmpeg", "-y",
                "-i", src_path,
                "-map_metadata", "-1",
                "-metadata", f"creation_time={creation_iso}Z",
                dst_path
            ]
        else:
            # Vídeos: re-encode h264/aac padrão para ampla compatibilidade
            cmd_fallback = [
                "ffmpeg", "-y",
                "-i", src_path,
                "-map_metadata", "-1",
                "-metadata", f"creation_time={creation_iso}Z",
                "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                "-c:a", "aac", "-b:a", "192k",
                dst_path
            ]
        run2 = subprocess.run(cmd_fallback, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if run2.returncode != 0:
            raise RuntimeError(f"ffmpeg falhou ao processar '{os.path.basename(src_path)}':\n{run2.stderr.decode(errors='ignore')}")
    return dst_path

# ---------------- Pipeline principal ----------------
def processar():
    input_folder = entrada_pasta.get()
    output_folder = saida_pasta.get()
    marca = entrada_marca.get() or "Samsung"
    modelo = entrada_modelo.get() or "SM-N975F"
    software = entrada_software.get() or "N975FXXS8HVE1"
    gps_on = gps_var.get()
    lat = float(entrada_lat.get() or 0)
    lon = float(entrada_lon.get() or 0)
    min_seg = int(entrada_min.get() or 30)
    max_seg = int(entrada_max.get() or 180)

    if not os.path.isdir(input_folder):
        print("📁 Pasta de entrada inválida.")
        return
    os.makedirs(output_folder, exist_ok=True)

    # Coletar todos os arquivos suportados
    all_exts = IMAGE_JPEG_EXTS | IMAGE_OTHER_EXTS | GIF_EXTS | VIDEO_EXTS
    arquivos = [f for f in os.listdir(input_folder) if os.path.splitext(f.lower())[1] in all_exts]
    if not arquivos:
        print("🔍 Nenhuma mídia suportada encontrada na pasta de entrada.")
        return

    arquivos = sorted(arquivos)

    # ---- Configs de HORA base (fixa/intervalo) ----
    hour_pat, minute_pat, second_pat = parse_hour_field(entrada_hora.get())
    hour_range = None
    if aleatorio_var.get():
        hora_ini_str = entrada_hora_random1.get().strip()
        hora_fim_str = entrada_hora_random2.get().strip()
        if hora_ini_str and hora_fim_str:
            try:
                h1 = int(hora_ini_str)
                h2 = int(hora_fim_str)
                hour_range = (max(0,min(23,h1)), max(0,min(23,h2)))
            except:
                pass

    # ---- PRÉ-SORTEIO de momentos (datas/horas) e ordenação cronológica ----
    momentos = []
    for _ in arquivos:
        # Data aleatória por arquivo (se habilitado), senão data do calendário
        if aleatorio_var.get() and entrada_data_random1.get().strip() and entrada_data_random2.get().strip():
            try:
                data_ini = datetime.strptime(entrada_data_random1.get().strip(), "%Y-%m-%d")
                data_fim = datetime.strptime(entrada_data_random2.get().strip(), "%Y-%m-%d")
                dias_dif = max(0, (data_fim - data_ini).days)
                data_base = (data_ini + timedelta(days=random.randint(0, dias_dif))).date()
            except:
                data_base = calendario.get_date()
        else:
            data_base = calendario.get_date()

        # Hora (fixa/parcial/intervalo aleatório)
        if hour_range is not None:
            base_time = build_time(None, None, None, hour_range)
        else:
            base_time = build_time(hour_pat, minute_pat, second_pat)

        momentos.append(datetime.combine(data_base, base_time))

    # Ordena do mais antigo para o mais recente
    momentos.sort()

    # ---- Aplica “salto” acumulado entre itens, preservando ordem sequencial de processamento ----
    acumulado = 0
    for i, filename in enumerate(arquivos):
        salto = random.randint(min_seg, max_seg)
        if i == 0:
            horario_foto = momentos[i]
        else:
            acumulado += salto
            horario_foto = momentos[i] + timedelta(seconds=acumulado)

        agora_nome = horario_foto.strftime("%Y%m%d_%H%M%S")
        ext = os.path.splitext(filename)[1].lower()
        prefix = "VID_" if ext in (VIDEO_EXTS | GIF_EXTS) else "IMG_"
        novo_nome = f"{prefix}{agora_nome}{ext if ext != '.jpeg' else '.jpg'}"  # normaliza .jpeg para .jpg no nome final

        src_path = os.path.join(input_folder, filename)
        dst_path = os.path.join(output_folder, novo_nome)

        try:
            if ext in IMAGE_JPEG_EXTS:
                # Sempre salvar como .jpg no destino
                dst_path = os.path.splitext(dst_path)[0] + ".jpg"
                dst_path = process_image_jpeg(
                    src_path, dst_path, horario_foto, marca, modelo, software, gps_on, lat, lon
                )
            else:
                # PNG, GIF e vídeos → ffmpeg
                if not FFMPEG_OK:
                    print(f"⚠️  ffmpeg não encontrado. Pulando '{filename}' (necessário para {ext}).")
                    continue
                dst_path = ensure_unique_path(dst_path)
                process_with_ffmpeg(src_path, dst_path, horario_foto)

            print(f"{filename} → {os.path.basename(dst_path)} ({horario_foto.strftime('%Y:%m:%d %H:%M:%S')})")

        except Exception as e:
            print(f"❌ Erro ao processar '{filename}': {e}")

    print("✅ Processamento concluído!")

# ===== GUI =====
root = Tk()
root.title("Editor de Metadados de Mídia (Fotos/Vídeos/GIF)")

Label(root, text="Pasta de entrada:").grid(row=0, column=0, sticky="w")
entrada_pasta = Entry(root, width=40)
entrada_pasta.insert(0, r"C:\meta\sujas")  # caminho padrão de entrada
entrada_pasta.grid(row=0, column=1)
Button(root, text="...", command=lambda: escolher_pasta(entrada_pasta)).grid(row=0, column=2)

saida_pasta = Entry(root, width=40)
saida_pasta.insert(0, r"C:\meta\limpas")  # caminho padrão de saída
saida_pasta.grid(row=1, column=1)
Button(root, text="...", command=lambda: escolher_pasta(saida_pasta)).grid(row=1, column=2)


Label(root, text="Marca (JPG):").grid(row=2, column=0, sticky="w")
entrada_marca = Entry(root); entrada_marca.insert(0,"Samsung"); entrada_marca.grid(row=2,column=1)

Label(root, text="Modelo (JPG):").grid(row=3, column=0, sticky="w")
entrada_modelo = Entry(root); entrada_modelo.insert(0,"SM-N975F"); entrada_modelo.grid(row=3,column=1)

Label(root, text="Software (JPG):").grid(row=4, column=0, sticky="w")
entrada_software = Entry(root); entrada_software.insert(0,"N975FXXS8HVE1"); entrada_software.grid(row=4,column=1)

Label(root, text="Data fixa:").grid(row=5, column=0, sticky="w")
calendario = DateEntry(root, date_pattern="yyyy-mm-dd"); calendario.grid(row=5, column=1)

Label(root, text="Hora fixa/parcial (ex 12, 12:30):").grid(row=6, column=0, sticky="w")
entrada_hora = Entry(root); entrada_hora.grid(row=6, column=1)

# Checkbutton para habilitar aleatório
aleatorio_var = BooleanVar()
def toggle_aleatorio():
    if aleatorio_var.get():
        label_data_rand.grid(row=7, column=0, sticky="w")
        entrada_data_random1.grid(row=7, column=1)
        entrada_data_random2.grid(row=7, column=2)

        label_hora_rand.grid(row=8, column=0, sticky="w")
        entrada_hora_random1.grid(row=8, column=1)
        entrada_hora_random2.grid(row=8, column=2)
    else:
        label_data_rand.grid_forget()
        entrada_data_random1.grid_forget()
        entrada_data_random2.grid_forget()
        label_hora_rand.grid_forget()
        entrada_hora_random1.grid_forget()
        entrada_hora_random2.grid_forget()

Checkbutton(root, text="Usar data/hora aleatória", variable=aleatorio_var,
            command=toggle_aleatorio).grid(row=7, column=0, sticky="w")

# Campos de data/hora aleatória (escondidos inicialmente)
label_data_rand = Label(root, text="Data aleatória (ini/fim):")
entrada_data_random1 = Entry(root); entrada_data_random2 = Entry(root)

label_hora_rand = Label(root, text="Hora aleatória (ini/fim):")
entrada_hora_random1 = Entry(root); entrada_hora_random2 = Entry(root)

Label(root, text="Intervalo min seg:").grid(row=9,column=0,sticky="w")
entrada_min = Entry(root); entrada_min.insert(0,"30"); entrada_min.grid(row=9,column=1)

Label(root, text="Intervalo max seg:").grid(row=10,column=0,sticky="w")
entrada_max = Entry(root); entrada_max.insert(0,"180"); entrada_max.grid(row=10,column=1)

gps_var = BooleanVar()
Checkbutton(root, text="Adicionar GPS (JPG)", variable=gps_var).grid(row=11, column=0, sticky="w")
entrada_lat = Entry(root); entrada_lat.insert(0,"0.0"); entrada_lat.grid(row=11,column=1)
entrada_lon = Entry(root); entrada_lon.insert(0,"0.0"); entrada_lon.grid(row=11,column=2)

Button(root, text="Processar", command=processar).grid(row=12, column=1)

root.mainloop()
