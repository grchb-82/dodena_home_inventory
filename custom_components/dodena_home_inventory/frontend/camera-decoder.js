/* Local ZXing decoding. Camera frames remain on the device. */
import {RGBLuminanceSource, BinaryBitmap, HybridBinarizer, BarcodeFormat,
  DecodeHintType, QRCodeReader, MultiFormatUPCEANReader, ReaderException, NotFoundException, FormatException, ChecksumException} from './vendor/zxing.js?v=0115';

const formats = new Map([[BarcodeFormat.EAN_8, 'ean_8'], [BarcodeFormat.EAN_13, 'ean_13'],
  [BarcodeFormat.UPC_A, 'upc_a'], [BarcodeFormat.QR_CODE, 'qr_code']]);
const hints = new Map([[DecodeHintType.POSSIBLE_FORMATS,
  [BarcodeFormat.EAN_8, BarcodeFormat.EAN_13, BarcodeFormat.UPC_A]], [DecodeHintType.TRY_HARDER, true]]);

export function decodeFrame(data, width, height) {
  if (!Number.isInteger(width) || !Number.isInteger(height) || width<1 || height<1 ||
      width*height>1280*1280 || data.length !== width*height*4) return null;
  const gray = new Uint8ClampedArray(width*height);
  for(let i=0,j=0;i<gray.length;i++,j+=4) gray[i]=(data[j]+2*data[j+1]+data[j+2])/4;
  const image = new BinaryBitmap(new HybridBinarizer(new RGBLuminanceSource(gray,width,height)));
  for (const reader of [new MultiFormatUPCEANReader(hints), new QRCodeReader()]) {
    try {
      const result = reader.decode(image,hints);
      const format = formats.get(result.getBarcodeFormat()), rawValue = result.getText();
      if(format && typeof rawValue==='string' && rawValue.length>0 && rawValue.length<=150) return {format,rawValue};
    } catch (error) {
      if (![ReaderException, NotFoundException, FormatException, ChecksumException].some(type => error instanceof type)) throw error;
    } finally { reader.reset(); }
  }
  return null;
}

export function localDecoder(){
  const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true});
  if(!ctx) throw Error('Lokale Bildverarbeitung nicht verfügbar.');
  return video=>{
    const scale=Math.min(1,1280/Math.max(video.videoWidth,video.videoHeight));
    const width=Math.floor(video.videoWidth*scale),height=Math.floor(video.videoHeight*scale);
    if(!width||!height)return null;
    if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height;}
    ctx.drawImage(video,0,0,width,height);
    return decodeFrame(ctx.getImageData(0,0,width,height).data,width,height);
  };
}
