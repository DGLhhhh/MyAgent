import os
import cv2.dnn
import numpy as np
import requests
from io import BytesIO
from datetime import datetime
from langchain_core.tools import tool
from app.common.logger import logger
import alibabacloud_oss_v2 as oss
from dotenv import load_dotenv

load_dotenv()

credentials_provider = oss.credentials.EnvironmentVariableCredentialsProvider()
cfg = oss.config.load_default()
cfg.credentials_provider = credentials_provider
cfg.region = 'cn-beijing'
oss_client = oss.Client(cfg)
OSS_ENDPOINT = os.getenv("OSS_ENDPOINT", "oss-cn-beijing.aliyuncs.com")
OSS_BUCKET = os.getenv("OSS_BUCKET")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
YOLO_DIR = os.path.join(PROJECT_ROOT, 'yolo11onnx')
ONNX_MODEL_PATH = os.path.join(YOLO_DIR, 'best.onnx')
CLASS_NAMES_PATH = os.path.join(YOLO_DIR, 'ruandai.txt')
RESULTS_DIR = os.path.join(PROJECT_ROOT, 'results')

os.makedirs(RESULTS_DIR, exist_ok=True)

class_names = []
with open(CLASS_NAMES_PATH, 'r') as f:
    for line in f:
        name = line.strip()
        class_names.append(name)

defect_colors = {
    'stick': (0, 0, 255),
    'insect': (0, 255, 0),
    'big': (255, 0, 0),
    'bubble': (255, 255, 0),
    'hair': (0, 255, 255),
    'pinggai': (255, 0, 255),
    'shuidi': (128, 0, 255),
    'xiebian': (0, 128, 255),
}


def load_image(image_input: str) -> np.ndarray:
    """加载图片，支持URL和base64编码"""
    if image_input.startswith('data:image'):
        import base64
        # 解析base64编码的图片
        header, data = image_input.split(',', 1)
        image_bytes = base64.b64decode(data)
        image = np.asarray(bytearray(image_bytes), dtype=np.uint8)
        return cv2.imdecode(image, cv2.IMREAD_COLOR)
    elif image_input.startswith('http://') or image_input.startswith('https://'):
        # 从URL下载图片
        response = requests.get(image_input, timeout=30)
        response.raise_for_status()
        image_bytes = BytesIO(response.content)
        image = np.asarray(bytearray(image_bytes.read()), dtype=np.uint8)
        return cv2.imdecode(image, cv2.IMREAD_COLOR)
    else:
        raise ValueError(f"不支持的图片格式: {image_input[:50]}...")


def detect_defects(image: np.ndarray) -> list:
    model = cv2.dnn.readNetFromONNX(ONNX_MODEL_PATH)

    [height, width, _] = image.shape
    length = max((height, width))
    padded_image = np.zeros((length, length, 3), np.uint8)
    padded_image[0:height, 0:width] = image

    scale = length / 640

    blob = cv2.dnn.blobFromImage(padded_image, scalefactor=1 / 255, size=(640, 640), swapRB=True)
    model.setInput(blob)

    outputs = model.forward()
    outputs = np.array([cv2.transpose(outputs[0])])

    rows = outputs.shape[1]

    boxes = []
    scores = []
    class_ids = []

    for i in range(rows):
        classes_scores = outputs[0][i][4:]
        (minScore, maxScore, minClassLoc, maxClassIndex) = cv2.minMaxLoc(classes_scores)
        if isinstance(maxClassIndex, tuple):
            maxClassIndex = maxClassIndex[0]
        if maxScore >= 0.25:
            box = [
                outputs[0][i][0] - (0.5 * outputs[0][i][2]),
                outputs[0][i][1] - (0.5 * outputs[0][i][3]),
                outputs[0][i][2],
                outputs[0][i][3],
            ]
            boxes.append(box)
            scores.append(maxScore)
            class_ids.append(maxClassIndex)

    result_boxes = cv2.dnn.NMSBoxes(boxes, scores, 0.25, 0.45, 0.5)

    detections = []

    result_boxes = np.array(result_boxes)
    
    if result_boxes.ndim == 0:
        indices = [int(result_boxes)]
    elif result_boxes.ndim == 1:
        if len(result_boxes) > 0 and isinstance(result_boxes[0], (np.ndarray, list)):
            indices = [int(x[0]) for x in result_boxes]
        else:
            indices = [int(x) for x in result_boxes]
    else:
        indices = [int(result_boxes[i][0]) for i in range(len(result_boxes))]
    
    for index in indices:
        box = boxes[index]
        detection = {
            "class_id": int(class_ids[index]),
            "class_name": class_names[class_ids[index]],
            "confidence": float(scores[index]),
            "box": {
                "x": round(box[0] * scale),
                "y": round(box[1] * scale),
                "width": round(box[2] * scale),
                "height": round(box[3] * scale)
            },
            "original_size": {
                "width": width,
                "height": height
            }
        }
        detections.append(detection)

    return detections


def draw_defects(image: np.ndarray, detections: list) -> np.ndarray:
    """在图片上绘制缺陷框"""
    result_image = image.copy()
    
    for i, det in enumerate(detections, 1):
        box = det['box']
        color = defect_colors.get(det['class_name'], (0, 0, 255))
        
        cv2.rectangle(
            result_image,
            (box['x'], box['y']),
            (box['x'] + box['width'], box['y'] + box['height']),
            color,
            3
        )
        
        label = f"{det['class_name']} {det['confidence']:.2f}"
        cv2.putText(
            result_image,
            label,
            (box['x'], box['y'] - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2
        )
        
        cv2.putText(
            result_image,
            f"#{i}",
            (box['x'], box['y'] + box['height'] + 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            2
        )
    
    return result_image


@tool
def defect_detection(image_input: str) -> str:
    """
    使用YOLO模型检测图片中的缺陷
    
    Args:
        image_input: 图片的URL地址或base64编码的图片数据
        
    Returns:
        检测结果的结构化数据，包含缺陷类别、置信度、位置信息和结果图片路径
    """
    logger.info(f"开始缺陷检测，图片输入类型: {'base64' if image_input.startswith('data:image') else 'URL'}")
    try:
        image = load_image(image_input)
        detections = detect_defects(image)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        result_filename = f"defect_result_{timestamp}.jpg"
        result_path = os.path.join(RESULTS_DIR, result_filename)
        
        if not detections:
            cv2.imwrite(result_path, image)
            
            success, img_encoded = cv2.imencode('.jpg', image)
            oss_url = None
            if success:
                img_bytes = img_encoded.tobytes()
                oss_client.put_object(
                    oss.PutObjectRequest(
                        bucket=OSS_BUCKET,
                        key=result_filename,
                        body=img_bytes,
                        content_type="image/jpeg"
                    )
                )
                oss_url = f"https://{OSS_BUCKET}.{OSS_ENDPOINT}/{result_filename}"
                logger.info(f"结果图片已上传至OSS: {oss_url}")
            
            return f"检测完成，未发现任何缺陷。结果图片已保存至: {result_path}\n{'在线链接: ' + oss_url if oss_url else ''}"
        
        result_image = draw_defects(image, detections)
        cv2.imwrite(result_path, result_image)
        
        success, img_encoded = cv2.imencode('.jpg', result_image)
        if success:
            img_bytes = img_encoded.tobytes()
            oss_client.put_object(
                oss.PutObjectRequest(
                    bucket=OSS_BUCKET,
                    key=result_filename,
                    body=img_bytes,
                    content_type="image/jpeg"
                )
            )
            oss_url = f"https://{OSS_BUCKET}.{OSS_ENDPOINT}/{result_filename}"
            logger.info(f"结果图片已上传至OSS: {oss_url}")
        else:
            oss_url = None
            logger.warning("图片编码失败，无法上传至OSS")
        
        high_conf = [d for d in detections if d['confidence'] >= 0.5]
        mid_conf = [d for d in detections if 0.3 <= d['confidence'] < 0.5]
        low_conf = [d for d in detections if d['confidence'] < 0.3]
        
        defect_items = []
        for i, det in enumerate(detections, 1):
            risk_level = "高" if det['confidence'] >= 0.5 else "中" if det['confidence'] >= 0.3 else "低"
            defect_items.append({
                "序号": i,
                "类别": det['class_name'],
                "置信度": f"{det['confidence']*100:.0f}%",
                "位置坐标": f"({det['box']['x']}, {det['box']['y']})",
                "尺寸": f"{det['box']['width']}×{det['box']['height']}",
                "风险等级": risk_level
            })
        
        data_output = f"""【缺陷检测数据】
检测时间: {datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')}
缺陷总数: {len(detections)}
高置信度缺陷: {len(high_conf)}
中置信度缺陷: {len(mid_conf)}
低置信度缺陷: {len(low_conf)}

【缺陷列表】
"""
        
        for item in defect_items:
            risk_emoji = "🔴" if item["风险等级"] == "高" else "🟡" if item["风险等级"] == "中" else "🟢"
            data_output += f"{item['序号']} | {item['类别']} | {item['置信度']} | {item['位置坐标']} | {item['尺寸']} | {risk_emoji} {item['风险等级']}\n"
        
        data_output += f"\n【重点关注】\n"
        if high_conf:
            for i, d in enumerate(high_conf, 1):
                data_output += f"- #{i} {d['class_name']}（置信度{d['confidence']*100:.0f}%）：位置({d['box']['x']}, {d['box']['y']})\n"
        else:
            data_output += "无高置信度缺陷\n"
        
        data_output += f"\n【结果文件】\n本地路径: {result_path}\n"
        if oss_url:
            data_output += f"在线链接: {oss_url}\n"
        
        return data_output
    
    except Exception as e:
        logger.error(f"缺陷检测失败: {str(e)}")
        return f"缺陷检测失败，错误信息: {str(e)}"