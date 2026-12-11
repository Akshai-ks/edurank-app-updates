import React, { useEffect, useState } from 'react';
import Lanyard from './Lanyard';
import './Lanyard.css';

function getInitials(name) {
  const parts = String(name || 'ST').trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return 'ST';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function loadImageSafe(url) {
  if (!url) return Promise.resolve(null);
  return new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

function drawRoundedRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  if (typeof ctx.roundRect === 'function') {
    ctx.roundRect(x, y, w, h, r);
  } else {
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r);
    ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }
}

function renderCardArtworkDataUrl(student, assets, side = 'front') {
  const W = 1024;
  const H = 1440;
  const canvas = document.createElement('canvas');
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext('2d');
  if (!ctx) return undefined;

  const fullName = String(student?.full_name || student?.name || 'Student').trim();
  const registerNumber = String(student?.register_number || '—');
  const schoolClass = String(student?.school_class || student?.school_class_name || '—');
  const division = String(student?.division || student?.division_name || '—');
  const academicYear = String(student?.academic_year || student?.academic_year_name || '—');
  const schoolShort = student?.school_short_name || 'VIVEKODAYAM BHSS';
  const schoolFull = student?.school_name || 'Vivekodayam Boys Higher Secondary School';
  const schoolLocation = student?.school_location || 'Thrissur, Kerala, India';

  // Navy-blue & champagne-gold ID card design
  ctx.fillStyle = '#FFFFFF';
  ctx.fillRect(0, 0, W, H);

  ctx.strokeStyle = '#E5DFD0';
  ctx.lineWidth = 10;
  ctx.strokeRect(16, 16, W - 32, H - 32);

  ctx.fillStyle = '#14243A';
  ctx.fillRect(0, 0, W, 52);
  ctx.fillStyle = '#D6B779';
  ctx.fillRect(0, 52, W, 10);

  if (side === 'front') {
    if (assets.logoImg) {
      ctx.save();
      drawRoundedRect(ctx, W / 2 - 60, 148, 120, 120, 26);
      ctx.clip();
      ctx.drawImage(assets.logoImg, W / 2 - 60, 148, 120, 120);
      ctx.restore();
    } else {
      ctx.fillStyle = '#14243A';
      drawRoundedRect(ctx, W / 2 - 60, 148, 120, 120, 28);
      ctx.fill();
      ctx.strokeStyle = '#D6B779';
      ctx.lineWidth = 5;
      ctx.stroke();
      ctx.fillStyle = '#D6B779';
      ctx.font = 'bold 44px system-ui, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('VB', W / 2, 224);
    }

    ctx.textAlign = 'center';
    ctx.fillStyle = '#14243A';
    ctx.font = 'bold 38px system-ui, sans-serif';
    ctx.fillText(schoolShort, W / 2, 324);

    ctx.fillStyle = '#7C8795';
    ctx.font = '600 24px system-ui, sans-serif';
    ctx.fillText('STUDENT IDENTITY CARD', W / 2, 368);

    ctx.strokeStyle = '#D6B779';
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(120, 404);
    ctx.lineTo(W - 120, 404);
    ctx.stroke();

    if (assets.photoImg) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(W / 2, 548, 108, 0, Math.PI * 2);
      ctx.clip();
      ctx.drawImage(assets.photoImg, W / 2 - 108, 440, 216, 216);
      ctx.restore();
      ctx.strokeStyle = '#D6B779';
      ctx.lineWidth = 7;
      ctx.beginPath();
      ctx.arc(W / 2, 548, 108, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      ctx.fillStyle = '#EAF0F6';
      ctx.strokeStyle = '#D6B779';
      ctx.lineWidth = 7;
      ctx.beginPath();
      ctx.arc(W / 2, 548, 108, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#14243A';
      ctx.font = 'bold 68px system-ui, sans-serif';
      ctx.fillText(getInitials(fullName), W / 2, 572);
    }

    let nameSize = 52;
    ctx.font = `bold ${nameSize}px system-ui, sans-serif`;
    while (ctx.measureText(fullName).width > W - 120 && nameSize > 32) {
      nameSize -= 2;
      ctx.font = `bold ${nameSize}px system-ui, sans-serif`;
    }
    ctx.fillStyle = '#14243A';
    ctx.fillText(fullName, W / 2, 740);

    ctx.fillStyle = '#14243A';
    drawRoundedRect(ctx, W / 2 - 220, 772, 440, 68, 34);
    ctx.fill();
    ctx.fillStyle = '#D6B779';
    ctx.font = 'bold 30px system-ui, sans-serif';
    ctx.fillText(`Class ${schoolClass}  •  Division ${division}`, W / 2, 817);

    ctx.fillStyle = '#F8F7F2';
    ctx.strokeStyle = '#E5DFD0';
    ctx.lineWidth = 4;
    drawRoundedRect(ctx, 84, 882, W - 168, 430, 32);
    ctx.fill();
    ctx.stroke();

    const rows = [
      ['Student Name', fullName.slice(0, 24)],
      ['Class', schoolClass],
      ['Division', division],
      ['Register No.', registerNumber],
      ['Academic Year', academicYear],
    ];
    rows.forEach(([label, val], idx) => {
      const y = 958 + idx * 78;
      ctx.textAlign = 'left';
      ctx.fillStyle = '#64748B';
      ctx.font = '600 28px system-ui, sans-serif';
      ctx.fillText(label, 128, y);
      ctx.textAlign = 'right';
      ctx.fillStyle = '#14243A';
      ctx.font = 'bold 30px system-ui, sans-serif';
      ctx.fillText(String(val), W - 128, y);
    });

    ctx.textAlign = 'center';
    ctx.fillStyle = '#7C8795';
    ctx.font = '600 22px system-ui, sans-serif';
    ctx.fillText('DRAG TO SWING  •  TAP TO FLIP', W / 2, 1384);
  } else {
    ctx.textAlign = 'center';
    ctx.fillStyle = '#14243A';
    ctx.font = 'bold 40px system-ui, sans-serif';
    ctx.fillText(schoolShort, W / 2, 230);
    ctx.fillStyle = '#64748B';
    ctx.font = '500 26px system-ui, sans-serif';
    ctx.fillText(schoolFull.slice(0, 44), W / 2, 282);
    ctx.fillText(schoolLocation, W / 2, 324);

    ctx.fillStyle = '#203B5C';
    ctx.font = '700 32px system-ui, sans-serif';
    ctx.fillText('Official Student Identification', W / 2, 680);

    ctx.fillStyle = '#F8F7F2';
    ctx.strokeStyle = '#E5DFD0';
    ctx.lineWidth = 4;
    drawRoundedRect(ctx, 108, 860, W - 216, 260, 28);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = '#14243A';
    ctx.font = 'bold 32px system-ui, sans-serif';
    ctx.fillText(fullName, W / 2, 932);
    ctx.font = '600 28px system-ui, sans-serif';
    ctx.fillText(`Class ${schoolClass}  •  Division ${division}`, W / 2, 994);
    ctx.fillStyle = '#475569';
    ctx.fillText(`Register No: ${registerNumber}  |  ${academicYear}`, W / 2, 1056);

    ctx.fillStyle = '#B9944A';
    ctx.font = '700 26px system-ui, sans-serif';
    ctx.fillText('EDURANK STUDENT PORTAL', W / 2, 1296);

    ctx.fillStyle = '#7C8795';
    ctx.font = '600 22px system-ui, sans-serif';
    ctx.fillText('TAP TO RETURN TO FRONT', W / 2, 1384);
  }

  return canvas.toDataURL('image/png');
}

export default function StudentLanyard({ student, photoUrl, logoUrl = '../assets/logo.png' }) {
  const [images, setImages] = useState({ front: undefined, back: undefined });

  useEffect(() => {
    let active = true;
    Promise.all([
      loadImageSafe(logoUrl),
      loadImageSafe(photoUrl || student?.photo_url),
    ]).then(([logoImg, photoImg]) => {
      if (!active) return;
      setImages({
        front: renderCardArtworkDataUrl(student, { logoImg, photoImg }, 'front'),
        back: renderCardArtworkDataUrl(student, { logoImg, photoImg }, 'back'),
      });
    });
    return () => {
      active = false;
    };
  }, [student, photoUrl, logoUrl]);

  return (
    <div className="student-lanyard">
      <Lanyard
        frontImage={images.front}
        backImage={images.back}
        imageFit="cover"
        orientation="portrait"
        finish="glossy"
        cardColor="#ffffff"
        cornerRadius={0.3}
        size={0.6}
        anchor="center"
        strapLength={0.5}
        strapColor="#14243A"
        strapWidth={0.65}
        metal="gold"
        gravity={1}
        damping={0.5}
        elasticity={0.5}
        breeze={0.5}
        interactive={true}
        intro={true}
      />
    </div>
  );
}
