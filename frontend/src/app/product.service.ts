import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../environments/environment';

export interface Product {
  id: number;
  nome: string;
  marca: string;
  valor: number;
  created_at: string;
  updated_at: string;
}

@Injectable({ providedIn: 'root' })
export class ProductService {
  private readonly apiUrl = `${environment.apiBaseUrl}/products`;

  constructor(private readonly http: HttpClient) {}

  getProducts(): Observable<Product[]> {
    return this.http.get<Product[]>(this.apiUrl);
  }

  createProduct(payload: { nome: string; marca: string; valor: number }): Observable<{ status: string }> {
    return this.http.post<{ status: string }>(this.apiUrl, payload);
  }

  updateProduct(
    id: number,
    payload: { nome: string; marca: string; valor: number }
  ): Observable<{ status: string }> {
    return this.http.put<{ status: string }>(`${this.apiUrl}/${id}`, payload);
  }

  deleteProduct(id: number): Observable<{ status: string }> {
    return this.http.delete<{ status: string }>(`${this.apiUrl}/${id}`);
  }
}
