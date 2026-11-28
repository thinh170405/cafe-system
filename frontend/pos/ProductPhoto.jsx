import React, { useState } from 'react';
import { Coffee, Leaf, CakeSlice, GlassWater } from 'lucide-react';
import demoPhotos from './demoPhotos.json';

const categoryIcons = {
  'Cà phê': Coffee,
  Trà: Leaf,
  Bánh: CakeSlice,
  'Sinh tố': GlassWater,
};

function Photo({ sources, category, className }) {
  const [index, setIndex] = useState(0);
  const src = sources[index];
  const Icon = categoryIcons[category] || Coffee;
  return (
    <span className={'product-photo ' + className} aria-hidden="true">
      {src ? (
        <img
          key={src}
          alt=""
          src={src}
          decoding="async"
          onError={() => setIndex(index + 1)}
        />
      ) : (
        <Icon size={32} />
      )}
    </span>
  );
}

export function ProductPhoto({ product, category, className = '' }) {
  const sources = [
    ...new Set([product.image_url, demoPhotos[product.name]].filter(Boolean)),
  ];
  return (
    <Photo
      key={JSON.stringify(sources)}
      sources={sources}
      category={category}
      className={className}
    />
  );
}
