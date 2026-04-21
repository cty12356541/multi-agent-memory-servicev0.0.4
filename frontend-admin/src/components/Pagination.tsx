import React from 'react'

interface PaginationProps {
  currentPage: number
  totalPages: number
  onPageChange: (page: number) => void
  maxVisiblePages?: number
}

export const Pagination: React.FC<PaginationProps> = ({
  currentPage,
  totalPages,
  onPageChange,
  maxVisiblePages = 5
}) => {
  if (totalPages <= 1) return null

  const visiblePages = React.useMemo(() => {
    const pages: number[] = []
    
    if (totalPages <= maxVisiblePages) {
      for (let i = 1; i <= totalPages; i++) {
        pages.push(i)
      }
    } else if (currentPage <= Math.floor(maxVisiblePages / 2)) {
      for (let i = 1; i <= maxVisiblePages; i++) {
        pages.push(i)
      }
    } else if (currentPage >= totalPages - Math.floor(maxVisiblePages / 2)) {
      for (let i = totalPages - maxVisiblePages + 1; i <= totalPages; i++) {
        pages.push(i)
      }
    } else {
      const startPage = currentPage - Math.floor(maxVisiblePages / 2)
      for (let i = 0; i < maxVisiblePages; i++) {
        pages.push(startPage + i)
      }
    }
    
    return pages
  }, [currentPage, totalPages, maxVisiblePages])

  return (
    <div className="pagination-controls">
      <button
        className="page-btn"
        onClick={() => onPageChange(Math.max(1, currentPage - 1))}
        disabled={currentPage === 1}
      >
        ← 上一页
      </button>
      
      <div className="page-numbers">
        {visiblePages.map((pageNum) => (
          <button
            key={pageNum}
            className={`page-number ${currentPage === pageNum ? 'active' : ''}`}
            onClick={() => onPageChange(pageNum)}
          >
            {pageNum}
          </button>
        ))}
      </div>
      
      <button
        className="page-btn"
        onClick={() => onPageChange(Math.min(totalPages, currentPage + 1))}
        disabled={currentPage >= totalPages}
      >
        下一页 →
      </button>
    </div>
  )
}
